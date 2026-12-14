"""
SRT Parser Module for SubRip Subtitle Files

This module provides functionality to parse SRT subtitle files
and match subtitle text with EDL events based on timecode overlap.

Author: Claude Code
Date: 2025-10-19
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pysrt
from timecode import Timecode

logger = logging.getLogger(__name__)

# SubRip formatting: <i>, <b>, <u>, <s>, <font ...> and their closing tags
SRT_HTML_TAG = re.compile(r"</?(?:i|b|u|s|font)(?:\s[^>]*)?>", re.IGNORECASE)
# ASS-style override blocks some tools write into SRT files, e.g. {\an8}
SRT_OVERRIDE_TAG = re.compile(r"\{\\[^}]*\}")


def strip_srt_formatting(text: str) -> str:
    """Remove formatting tags from SRT subtitle text.

    The images are rendered in a single style, so italic/bold/colour tags
    would otherwise show up literally in the picture.

    Args:
        text: Raw subtitle text

    Returns:
        Text without formatting tags, one line per subtitle row
    """
    text = SRT_OVERRIDE_TAG.sub("", SRT_HTML_TAG.sub("", text))

    # Tidy the spaces (and any empty line) the tags leave behind
    lines = (" ".join(line.split()) for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def srt_time_to_timecode(srt_time: pysrt.SubRipTime, fps: float) -> Timecode:
    """Convert an SRT time to the timeline timecode it was exported from.

    The mapping is one-to-one: hours, minutes and seconds are kept as they
    are and the milliseconds become the frame within that second, so
    01:00:00,000 is 01:00:00:00 at any frame rate (including 23.976 and
    29.97, where timecode does not run at wall-clock speed).

    Args:
        srt_time: Start or end time of an SRT cue
        fps: Frame rate of the timeline

    Returns:
        Timecode object at the given frame rate
    """
    # Frames per timecode second: 24 for 23.976, 30 for 29.97
    nominal_fps = round(float(fps))
    frame = round(srt_time.milliseconds * nominal_fps / 1000)

    second_start = Timecode(fps, "00:00:00:00")
    if second_start.drop_frame:
        # Drop-frame timecode has no frames ;00 and ;01 at the start of a
        # minute (except every tenth minute) - use the first frame that exists
        dropped = round(float(fps) * 0.066666)
        if srt_time.seconds == 0 and srt_time.minutes % 10 != 0:
            frame = max(frame, dropped)

    separator = ";" if second_start.drop_frame else ":"
    second_start = Timecode(
        fps,
        f"{srt_time.hours:02d}:{srt_time.minutes:02d}:{srt_time.seconds:02d}{separator}00",
    )

    # Adding frames (rather than writing them into the string) carries into
    # the next second when the milliseconds round up to a whole second
    return second_start + frame if frame else second_start


class SRTSubtitle:
    """Represents a single subtitle from an SRT file"""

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
            return not (sub_time_out_frames <= event_in.frames or
                       sub_time_in_frames >= event_out.frames)
        except Exception as e:
            logger.warning(f"Error checking overlap for subtitle {self.subtitle_number}: {e}")
            return False

    def __repr__(self):
        return f"SRTSubtitle({self.subtitle_number}, {self.time_in}, {self.time_out}, '{self.text[:30]}...')"


def parse_srt_file(srt_path, fps=30):
    """
    Parse an SRT (SubRip) subtitle file and extract subtitles.

    SRT times use milliseconds (HH:MM:SS,MS). They are mapped one-to-one onto
    timeline timecode (see srt_time_to_timecode): 01:00:00,000 becomes
    01:00:00:00 at the specified FPS.

    Args:
        srt_path: Path to SRT file
        fps: Frame rate for timecode conversion (default: 30)

    Returns:
        Tuple of (subtitles_list, fps)
        - subtitles_list: List of SRTSubtitle objects
        - fps: The FPS used for parsing

    Raises:
        FileNotFoundError: If SRT file doesn't exist
        Exception: If parsing fails
    """
    srt_path = Path(srt_path)

    if not srt_path.exists():
        raise FileNotFoundError(f"SRT file not found: {srt_path}")

    logger.info(f"Parsing SRT file: {srt_path} at {fps} fps")

    subtitles = []

    try:
        # Parse SRT file using pysrt
        srt_subs = pysrt.open(srt_path, encoding='utf-8')

        for srt_sub in srt_subs:
            # SRT times mirror the timeline timecode they were exported from
            time_in = srt_time_to_timecode(srt_sub.start, fps)
            time_out = srt_time_to_timecode(srt_sub.end, fps)

            # Get text without formatting tags (<i>, <font>, {\an8}...)
            text = strip_srt_formatting(srt_sub.text)

            # Create subtitle object
            subtitle = SRTSubtitle(srt_sub.index, time_in, time_out, text)
            subtitles.append(subtitle)

            logger.debug(f"Parsed subtitle {srt_sub.index}: {time_in} -> {time_out}: {text[:50]}")

        logger.info(f"Successfully parsed {len(subtitles)} subtitles from {srt_path} at {fps} fps")

    except Exception as e:
        logger.error(f"Error parsing SRT file {srt_path}: {e}")
        raise

    return subtitles, fps


def match_subtitles_to_events(df, subtitles, fps, srt_start_time=None):
    """
    Match SRT subtitles to EDL events based on timeline timecode overlap.

    Subtitles are matched against 'Record In' and 'Record Out' (timeline positions)
    rather than 'Timecode In' and 'Timecode Out' (source media timecodes).

    Args:
        df: DataFrame with EDL events (must have 'Record In' and 'Record Out' columns)
        subtitles: List of SRTSubtitle objects
        fps: Frame rate for timecode calculations
        srt_start_time: Record In timecode (HH:MM:SS:FF string) where the first SRT subtitle should align.
                        The offset is automatically calculated based on the first subtitle's timecode.

    Returns:
        DataFrame with new 'Subtitles' column containing matched subtitle text
    """
    if subtitles is None or len(subtitles) == 0:
        logger.warning("No subtitles to match")
        return df

    # Calculate offset if SRT start time is provided
    offset = None
    if srt_start_time:
        # Get the timecode of the first subtitle
        first_subtitle_tc = subtitles[0].time_in

        # Parse the user-defined start time
        start_time_tc = Timecode(fps, srt_start_time)

        # Calculate offset as frame count (can be negative)
        # Positive offset = subtract from subtitles (move earlier)
        # Negative offset = add to subtitles (move later)
        offset = first_subtitle_tc.frames - start_time_tc.frames

        logger.info(f"SRT Start Time: {srt_start_time}")
        logger.info(f"First SRT subtitle at: {first_subtitle_tc}")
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
