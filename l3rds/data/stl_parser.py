"""
STL Parser Module for EBU N19 STL Subtitle Files

This module provides functionality to parse EBU N19 STL (EBU Tech 3264) subtitle files
and match subtitle text with EDL events based on timecode overlap.

Author: Claude Code
Date: 2025-10-18
"""

from __future__ import annotations

import struct
import logging
import unicodedata
from pathlib import Path
from timecode import Timecode

logger = logging.getLogger(__name__)

# --- EBU Tech 3264 text field (TF) decoding -------------------------------

# Control codes inside the text field
STL_NEWLINE = 0x8A  # CR/LF
STL_UNUSED_SPACE = 0x8F  # padding after the end of the text

# Character Code Table (GSI bytes 12-13) -> Python codec for bytes >= 0xA0.
# "00" (Latin, ISO 6937) has no stdlib codec and is decoded by hand below.
STL_CCT_CODECS = {
    "01": "iso8859_5",  # Latin/Cyrillic
    "02": "iso8859_6",  # Latin/Arabic
    "03": "iso8859_7",  # Latin/Greek
    "04": "iso8859_8",  # Latin/Hebrew
}

# ISO 6937 non-spacing diacritics: these PRECEDE the letter they modify
ISO6937_DIACRITICS = {
    0xC1: "\u0300",  # grave
    0xC2: "\u0301",  # acute
    0xC3: "\u0302",  # circumflex
    0xC4: "\u0303",  # tilde
    0xC5: "\u0304",  # macron
    0xC6: "\u0306",  # breve
    0xC7: "\u0307",  # dot above
    0xC8: "\u0308",  # diaeresis
    0xCA: "\u030A",  # ring above
    0xCB: "\u0327",  # cedilla
    0xCD: "\u030B",  # double acute
    0xCE: "\u0328",  # ogonek
    0xCF: "\u030C",  # caron
}

# ISO 6937 single-byte characters that differ from Latin-1
ISO6937_CHARS = {
    0xA4: "$", 0xA6: "", 0xA8: "\u00A4", 0xA9: "\u2018", 0xAA: "\u201C",
    0xAC: "\u2190", 0xAD: "\u2191", 0xAE: "\u2192", 0xAF: "\u2193",
    0xB4: "\u00D7", 0xB8: "\u00F7", 0xB9: "\u2019", 0xBA: "\u201D",
    0xD0: "\u2015", 0xD1: "\u00B9", 0xD2: "\u00AE", 0xD3: "\u00A9",
    0xD4: "\u2122", 0xD5: "\u266A", 0xD6: "\u00AC", 0xD7: "\u00A6",
    0xDC: "\u215B", 0xDD: "\u215C", 0xDE: "\u215D", 0xDF: "\u215E",
    0xE0: "\u2126", 0xE1: "\u00C6", 0xE2: "\u0110", 0xE3: "\u00AA",
    0xE4: "\u0126", 0xE6: "\u0132", 0xE7: "\u013F", 0xE8: "\u0141",
    0xE9: "\u00D8", 0xEA: "\u0152", 0xEB: "\u00BA", 0xEC: "\u00DE",
    0xED: "\u0166", 0xEE: "\u014A", 0xEF: "\u0149",
    0xF0: "\u0138", 0xF1: "\u00E6", 0xF2: "\u0111", 0xF3: "\u00F0",
    0xF4: "\u0127", 0xF5: "\u0131", 0xF6: "\u0133", 0xF7: "\u0140",
    0xF8: "\u0142", 0xF9: "\u00F8", 0xFA: "\u0153", 0xFB: "\u00DF",
    0xFC: "\u00FE", 0xFD: "\u0167", 0xFE: "\u014B", 0xFF: "\u00AD",
}


def decode_stl_text(text_bytes: bytes, cct: str = "00") -> str:
    """Decode an STL text field (TF) into a plain string.

    - 0x8A (CR/LF) becomes a newline
    - 0x8F (unused space) padding is removed
    - teletext control codes (0x00-0x1F) become a space, as they display
    - italic/underline/boxing (0x80-0x85) and reserved codes (0x86-0x9F) are dropped
    - printable characters are decoded with the file's Character Code Table

    Args:
        text_bytes: Raw text field bytes (may span several TTI blocks)
        cct: Character Code Table number from the GSI block ("00"-"04")

    Returns:
        Decoded text, one line per subtitle row, with blank lines removed
    """
    codec = STL_CCT_CODECS.get(cct)
    chars: list[str] = []
    pending_diacritic = ""

    for byte in text_bytes:
        if byte == STL_NEWLINE:
            chars.append("\n")
            pending_diacritic = ""
        elif byte < 0x20:
            # Teletext control code (colour, box, height...): it occupies a
            # character cell and displays as a space, so it can be the only
            # separator between two words
            chars.append(" ")
        elif 0x80 <= byte <= 0x9F:
            # Non-spacing control code (italic/underline/boxing, 0x8F padding)
            continue
        elif byte < 0x80:
            char = chr(byte)
            if pending_diacritic:
                # Diacritic + letter -> single composed character where one exists
                char = unicodedata.normalize("NFC", char + pending_diacritic)
                pending_diacritic = ""
            chars.append(char)
        elif codec:
            chars.append(bytes([byte]).decode(codec, errors="ignore"))
        elif byte in ISO6937_DIACRITICS:
            pending_diacritic = ISO6937_DIACRITICS[byte]
        else:
            chars.append(ISO6937_CHARS.get(byte, chr(byte)))

    # Trim each line and collapse the runs of spaces left by control codes
    lines = (" ".join(line.split()) for line in "".join(chars).split("\n"))
    return "\n".join(line for line in lines if line)


class STLSubtitle:
    """Represents a single subtitle from an STL file"""

    def __init__(self, subtitle_number, time_in, time_out, text):
        """
        Initialize a subtitle entry.

        Args:
            subtitle_number: Sequential subtitle number
            time_in: Timecode object for subtitle start
            time_out: Timecode object for subtitle end
            text: Subtitle text content
        """
        self.subtitle_number = subtitle_number
        self.time_in = time_in  # Timecode object
        self.time_out = time_out  # Timecode object
        self.text = text

    def overlaps(self, record_in, record_out, fps=30, offset=None):
        """
        Check if subtitle overlaps with EDL event timecode range.

        Args:
            record_in: Record In timecode string (HH:MM:SS:FF)
            record_out: Record Out timecode string (HH:MM:SS:FF)
            fps: Frame rate for timecode calculations
            offset: Frame offset to apply to subtitle timecodes (integer, can be negative)
                   Positive offset = subtract from subtitles (move earlier)
                   Negative offset = add to subtitles (move later)

        Returns:
            True if there is any overlap between subtitle and event
        """
        try:
            event_in = Timecode(fps, record_in)
            event_out = Timecode(fps, record_out)

            # Apply offset to subtitle timecodes if provided
            if offset is not None:
                # Subtract offset (positive offset moves subtitles earlier, negative moves later)
                sub_time_in_frames = self.time_in.frames - offset
                sub_time_out_frames = self.time_out.frames - offset

                # Ensure we don't go below frame 1 (Timecode library minimum)
                if sub_time_in_frames < 1 or sub_time_out_frames < 1:
                    return False
            else:
                sub_time_in_frames = self.time_in.frames
                sub_time_out_frames = self.time_out.frames

            # Check for any overlap
            # No overlap if: subtitle ends before event starts OR subtitle starts after event ends
            return not (sub_time_out_frames <= event_in.frames or
                       sub_time_in_frames >= event_out.frames)
        except Exception as e:
            logger.warning(f"Error checking overlap for subtitle {self.subtitle_number}: {e}")
            return False

    def __repr__(self):
        return f"STLSubtitle({self.subtitle_number}, {self.time_in}, {self.time_out}, '{self.text[:30]}...')"


def detect_stl_fps(stl_path):
    """
    Attempt to detect FPS from STL file GSI block.

    This function tries multiple methods to detect the frame rate:
    1. Parse DFC (Disk Format Code) field from GSI block
    2. Infer from maximum frame numbers in TTI blocks (less reliable)

    Args:
        stl_path: Path to STL file

    Returns:
        Detected FPS as float, or None if detection fails
    """
    stl_path = Path(stl_path)

    try:
        with open(stl_path, 'rb') as f:
            # Read GSI block (1024 bytes)
            gsi = f.read(1024)

            if len(gsi) < 1024:
                logger.warning(f"STL file too small (< 1024 bytes): {stl_path}")
                return None

            # Method 1: Check DFC field (bytes 3-10, 8 bytes)
            # DFC should contain strings like "STL25.01", "STL30.01", etc.
            dfc = gsi[3:11].decode('ascii', errors='ignore').strip()
            logger.debug(f"DFC field: '{dfc}'")

            if 'STL25' in dfc:
                logger.info(f"Detected 25 fps from DFC field")
                return 25.0
            elif 'STL30' in dfc:
                logger.info(f"Detected 30 fps from DFC field")
                return 30.0
            elif 'STL24' in dfc:
                logger.info(f"Detected 24 fps from DFC field")
                return 24.0
            elif 'STL23' in dfc:
                logger.info(f"Detected 23.976 fps from DFC field")
                return 23.976
            elif 'STL29' in dfc:
                logger.info(f"Detected 29.97 fps from DFC field")
                return 29.97

            # Method 2: Infer from max frame numbers (less reliable)
            logger.debug("DFC field empty or invalid, attempting frame number inference")

            max_frame = 0
            block_count = 0

            # Read TTI blocks (128 bytes each)
            while True:
                tti = f.read(128)
                if len(tti) < 128:
                    break

                block_count += 1

                # Extract frame numbers from TCI (bytes 5-9) and TCO (bytes 9-13)
                try:
                    _, _, _, frames_in = struct.unpack('4B', tti[5:9])
                    _, _, _, frames_out = struct.unpack('4B', tti[9:13])
                    max_frame = max(max_frame, frames_in, frames_out)
                except:
                    continue

            logger.debug(f"Analyzed {block_count} TTI blocks, max frame: {max_frame}")

            # Infer FPS from max frame number
            if max_frame <= 23:
                logger.warning(f"Inferred 23.976 fps from max frame {max_frame} (ambiguous - consider using --subtitle-fps)")
                return 23.976
            elif max_frame <= 24:
                logger.warning(f"Inferred 24 fps from max frame {max_frame} (ambiguous - consider using --subtitle-fps)")
                return 24.0
            elif max_frame <= 25:
                logger.warning(f"Inferred 25 fps from max frame {max_frame} (ambiguous - consider using --subtitle-fps)")
                return 25.0
            elif max_frame <= 29:
                logger.warning(f"Inferred 29.97 fps from max frame {max_frame} (ambiguous - consider using --subtitle-fps)")
                return 29.97
            else:
                logger.warning(f"Inferred 30 fps from max frame {max_frame}")
                return 30.0

    except Exception as e:
        logger.error(f"Error detecting STL FPS: {e}")
        return None

    logger.warning("Could not detect FPS from STL file")
    return None


def parse_stl_file(stl_path, fps=None):
    """
    Parse an EBU N19 STL file and extract subtitles.

    Args:
        stl_path: Path to STL file
        fps: Frame rate (optional). If None, attempts auto-detection.
             User-provided FPS ALWAYS overrides auto-detection.

    Returns:
        Tuple of (subtitles_list, effective_fps)
        - subtitles_list: List of STLSubtitle objects
        - effective_fps: The FPS used for parsing

    Raises:
        ValueError: If FPS cannot be determined
        FileNotFoundError: If STL file doesn't exist
    """
    stl_path = Path(stl_path)

    if not stl_path.exists():
        raise FileNotFoundError(f"STL file not found: {stl_path}")

    # Determine effective FPS
    if fps is not None:
        # User override - always takes precedence
        logger.info(f"Using user-specified FPS: {fps}")
        effective_fps = fps
    else:
        # Attempt auto-detection
        logger.info(f"Attempting to auto-detect FPS from STL file: {stl_path}")
        detected_fps = detect_stl_fps(stl_path)

        if detected_fps:
            logger.info(f"Auto-detected FPS: {detected_fps}")
            effective_fps = detected_fps
        else:
            raise ValueError(
                f"Cannot auto-detect FPS for {stl_path}. "
                "Please specify FPS using --subtitle-fps argument or the GUI Frame Rate control."
            )

    # Parse STL file
    subtitles = []

    try:
        with open(stl_path, 'rb') as f:
            # Skip GSI block (1024 bytes)
            gsi = f.read(1024)

            if len(gsi) < 1024:
                raise ValueError(f"Invalid STL file (too small): {stl_path}")

            # Character Code Table (GSI bytes 12-13): which character set the text uses
            cct = gsi[12:14].decode('ascii', errors='ignore').strip() or "00"
            logger.debug(f"Character code table: {cct}")

            # Text of subtitles that continue across extension blocks, keyed by (SGN, SN)
            pending_text = {}

            # Parse TTI blocks (128 bytes each)
            block_num = 0
            while True:
                tti = f.read(128)
                if len(tti) < 128:
                    break

                block_num += 1

                try:
                    # Parse TTI block structure
                    sgn = tti[0]  # Subtitle Group Number
                    sn = struct.unpack('>H', tti[1:3])[0]  # Subtitle Number (big-endian)
                    ebn = tti[3]  # Extension Block Number
                    cs = tti[4]   # Cumulative Status

                    # Time Code In (TCI): bytes 5-9 (HH:MM:SS:FF)
                    tci_h, tci_m, tci_s, tci_f = struct.unpack('4B', tti[5:9])

                    # Time Code Out (TCO): bytes 9-13 (HH:MM:SS:FF)
                    tco_h, tco_m, tco_s, tco_f = struct.unpack('4B', tti[9:13])

                    # Vertical Position, Justification Code, Comment Flag
                    vp = tti[13]
                    jc = tti[14]
                    cf = tti[15]

                    # Text Field: bytes 16-127 (112 bytes)
                    text_bytes = tti[16:128]

                    # CF 0x01 = the text field holds a comment, not subtitle text
                    if cf == 1:
                        continue

                    # EBN 0xFE = user data, not subtitle text
                    if ebn == 0xFE:
                        continue

                    # EBN 0x00-0xEF = the text continues in the next block of this
                    # subtitle; hold on to it until the last block (EBN 0xFF) arrives
                    text_bytes = text_bytes.replace(bytes([STL_UNUSED_SPACE]), b'')
                    if ebn != 0xFF:
                        pending_text[(sgn, sn)] = pending_text.get((sgn, sn), b'') + text_bytes
                        continue

                    text_bytes = pending_text.pop((sgn, sn), b'') + text_bytes

                    # Decode text (line breaks, control codes, character set)
                    text = decode_stl_text(text_bytes, cct)

                    # Skip empty subtitles
                    if not text:
                        continue

                    # Create Timecode objects
                    tci_str = f"{tci_h:02d}:{tci_m:02d}:{tci_s:02d}:{tci_f:02d}"
                    tco_str = f"{tco_h:02d}:{tco_m:02d}:{tco_s:02d}:{tco_f:02d}"

                    time_in = Timecode(effective_fps, tci_str)
                    time_out = Timecode(effective_fps, tco_str)

                    # Create subtitle object
                    subtitle = STLSubtitle(sn, time_in, time_out, text)
                    subtitles.append(subtitle)

                    logger.debug(f"Parsed subtitle {sn}: {tci_str} -> {tco_str}: {text[:50]}")

                except Exception as e:
                    logger.warning(f"Error parsing TTI block {block_num}: {e}")
                    continue

            logger.info(f"Successfully parsed {len(subtitles)} subtitles from {stl_path} at {effective_fps} fps")

    except Exception as e:
        logger.error(f"Error parsing STL file {stl_path}: {e}")
        raise

    return subtitles, effective_fps


def match_subtitles_to_events(df, subtitles, fps, stl_start_time=None):
    """
    Match subtitles to EDL events based on timeline timecode overlap.

    Subtitles are matched against 'Record In' and 'Record Out' (timeline positions)
    rather than 'Timecode In' and 'Timecode Out' (source media timecodes), since STL files
    are aligned to the final timeline edit.

    Args:
        df: DataFrame with EDL events (must have 'Record In' and 'Record Out' columns)
        subtitles: List of STLSubtitle objects
        fps: Frame rate for timecode calculations
        stl_start_time: Record In timecode (HH:MM:SS:FF string) where the first STL subtitle should align.
                        The offset is automatically calculated based on the first subtitle's timecode.

    Returns:
        DataFrame with new 'Subtitles' column containing matched subtitle text
    """
    if subtitles is None or len(subtitles) == 0:
        logger.warning("No subtitles to match")
        return df

    # Calculate offset if STL start time is provided
    offset = None
    if stl_start_time:
        # Get the timecode of the first subtitle
        first_subtitle_tc = subtitles[0].time_in

        # Parse the user-defined start time
        start_time_tc = Timecode(fps, stl_start_time)

        # Calculate offset as frame count (can be negative)
        # Positive offset = subtract from subtitles (move earlier)
        # Negative offset = add to subtitles (move later)
        offset = first_subtitle_tc.frames - start_time_tc.frames

        logger.info(f"STL Start Time: {stl_start_time}")
        logger.info(f"First STL subtitle at: {first_subtitle_tc}")
        if offset > 0:
            logger.info(f"Calculated offset: -{offset} frames (subtitles will be moved earlier)")
        elif offset < 0:
            logger.info(f"Calculated offset: +{-offset} frames (subtitles will be moved later)")
        else:
            logger.info(f"No offset needed (already aligned)")

    # Match against record timecodes (timeline positions)
    if 'Record In' in df.columns and 'Record Out' in df.columns:
        timecode_in_col = 'Record In'
        timecode_out_col = 'Record Out'
        if offset:
            logger.info(f"Matching subtitles against timeline positions (Record In/Out) with offset {offset}")
        else:
            logger.info("Matching subtitles against timeline positions (Record In/Out)")
    # Fall back to source timecodes if record timecodes not available
    elif 'Timecode In' in df.columns and 'Timecode Out' in df.columns:
        timecode_in_col = 'Timecode In'
        timecode_out_col = 'Timecode Out'
        logger.warning("Record timecodes not available, falling back to source timecodes (Timecode In/Out)")
    else:
        logger.error("DataFrame missing required timecode columns")
        return df

    # Create new column for subtitles
    subtitle_texts = []

    for idx, row in df.iterrows():
        tc_in = str(row[timecode_in_col])
        tc_out = str(row[timecode_out_col])

        # Find all subtitles that overlap with this event
        matching_subs = []
        for sub in subtitles:
            if sub.overlaps(tc_in, tc_out, fps, offset=offset):
                matching_subs.append(sub.text)

        # Join multiple subtitles with " | "
        if matching_subs:
            subtitle_text = " | ".join(matching_subs)
            logger.debug(f"Event {idx+1} ({tc_in} - {tc_out}): Matched {len(matching_subs)} subtitle(s)")
        else:
            subtitle_text = ""

        subtitle_texts.append(subtitle_text)

    # Add column to DataFrame
    df['Subtitles'] = subtitle_texts

    matched_count = sum(1 for text in subtitle_texts if text)
    logger.info(f"Matched subtitles to {matched_count} of {len(df)} events")

    return df
