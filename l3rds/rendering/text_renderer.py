"""Text rendering utilities.

This module provides functionality for rendering text with various effects
like letter spacing and text transformations.
"""

from __future__ import annotations

from PIL import ImageDraw, ImageFont

from l3rds.resources.colors import ColorParser
from l3rds.utils.logger import get_logger

logger = get_logger(__name__)


class TextTransformer:
    """Transforms text case.

    Example:
        >>> transformer = TextTransformer()
        >>> transformer.transform("hello", "upper")
        'HELLO'
    """

    @staticmethod
    def transform(text: str, transform_type: str) -> str:
        """Transform text based on the specified type.

        Args:
            text: Text to transform
            transform_type: Transformation (none, upper, lower, title, capitalize, swapcase)

        Returns:
            Transformed text

        Example:
            >>> TextTransformer.transform("hello world", "title")
            'Hello World'
        """
        if transform_type == "upper":
            return text.upper()
        elif transform_type == "lower":
            return text.lower()
        elif transform_type == "title":
            return text.title()
        elif transform_type == "capitalize":
            return text.capitalize()
        elif transform_type == "swapcase":
            return text.swapcase()
        else:  # 'none' or any other value
            return text


class TextRenderer:
    """Renders text with various effects and transformations.

    This class handles all aspects of text rendering including:
    - Letter spacing
    - Text transformations
    - Color application
    - Dimension calculation

    Attributes:
        color_parser: ColorParser instance

    Example:
        >>> renderer = TextRenderer()
        >>> renderer.draw_text(draw, (100, 100), "Hello", font, "white")
    """

    def __init__(self, color_parser: ColorParser | None = None):
        """Initialize text renderer.

        Args:
            color_parser: ColorParser instance (creates default if None)
        """
        self.color_parser = color_parser or ColorParser()

    @staticmethod
    def _uses_spacing(text: str, letter_spacing: int) -> bool:
        """Check whether text must be laid out character by character."""
        return letter_spacing != 0 and len(text) > 1

    @staticmethod
    def _line_pitch(draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont) -> int:
        """Get the vertical distance between lines, as Pillow's multi-line layout uses."""
        one_line = draw.textbbox((0, 0), "A", font=font)
        two_lines = draw.textbbox((0, 0), "A\nA", font=font)
        return two_lines[3] - one_line[3]

    @staticmethod
    def _spaced_offsets(
        draw: ImageDraw.ImageDraw,
        line: str,
        font: ImageFont.FreeTypeFont,
        letter_spacing: int,
    ) -> tuple[list[tuple[int, str]], int]:
        """Lay out one line with letter spacing.

        Each character advances by its normal (kerned) width plus
        letter_spacing pixels, so the value really is pixels and negative
        values tighten the text.

        Args:
            draw: ImageDraw object
            line: Single line of text (no newlines)
            font: Font to use
            letter_spacing: Extra pixels between characters (may be negative)

        Returns:
            Tuple of (list of (x offset, character), total line width)
        """
        offsets: list[tuple[int, str]] = []
        x = 0.0

        for index, char in enumerate(line):
            offsets.append((round(x), char))
            if index < len(line) - 1:
                # Advance to the next character, keeping the font's kerning:
                # length of the pair minus the length of its second character
                pair = line[index:index + 2]
                advance = draw.textlength(pair, font=font) - draw.textlength(pair[1], font=font)
                x += advance + letter_spacing
            else:
                x += draw.textlength(char, font=font)

        return offsets, max(0, round(x))

    def _spaced_glyphs(
        self,
        draw: ImageDraw.ImageDraw,
        position: tuple[int, int],
        text: str,
        font: ImageFont.FreeTypeFont,
        letter_spacing: int,
    ) -> list[tuple[tuple[int, int], str]]:
        """Get the position of every character of letter-spaced text.

        Args:
            draw: ImageDraw object
            position: (x, y) of the text block
            text: Text to lay out (may contain newlines)
            font: Font to use
            letter_spacing: Extra pixels between characters

        Returns:
            List of ((x, y), character)
        """
        x, y = position
        line_pitch = self._line_pitch(draw, font) if "\n" in text else 0
        glyphs: list[tuple[tuple[int, int], str]] = []

        for line in text.split("\n"):
            offsets, _ = self._spaced_offsets(draw, line, font, letter_spacing)
            glyphs.extend(((x + offset, y), char) for offset, char in offsets)
            y += line_pitch

        return glyphs

    def _effect_positions(
        self,
        draw: ImageDraw.ImageDraw,
        position: tuple[int, int],
        text: str,
        font: ImageFont.FreeTypeFont,
        letter_spacing: int,
    ) -> list[tuple[tuple[int, int], str, ImageFont.FreeTypeFont]]:
        """Get (position, text, font) entries that reproduce how text is drawn.

        Letter-spaced text is returned one character per entry, so shadows and
        outlines land exactly under the characters.
        """
        if self._uses_spacing(text, letter_spacing):
            return [
                (glyph_position, char, font)
                for glyph_position, char in self._spaced_glyphs(
                    draw, position, text, font, letter_spacing
                )
            ]

        return [(position, text, font)]

    def wrap_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        font: ImageFont.FreeTypeFont,
        max_width: int,
        letter_spacing: int = 0,
        transform: str = "none",
    ) -> list[str]:
        """Wrap text to fit within max width.

        This method breaks text into multiple lines to ensure each line
        fits within the specified maximum width. It preserves explicit
        newline characters (\n) in the text before applying word wrapping.

        Args:
            draw: ImageDraw object
            text: Text to wrap (may contain \n for explicit line breaks)
            font: Font to use
            max_width: Maximum width in pixels
            letter_spacing: Character spacing
            transform: Text transformation

        Returns:
            List of text lines

        Example:
            >>> renderer = TextRenderer()
            >>> lines = renderer.wrap_text(draw, "Long text here", font, 200)
            ['Long text', 'here']
            >>> lines = renderer.wrap_text(draw, "Line 1\nLine 2", font, 200)
            ['Line 1', 'Line 2']
        """
        # Transform text first
        transformed_text = TextTransformer.transform(text, transform)

        # Split on explicit newlines first to preserve intentional line breaks
        explicit_lines = transformed_text.split('\n')

        # Word-wrap each explicit line
        all_lines = []
        for line in explicit_lines:
            # Split into words
            words = line.split()
            if not words:
                # Empty line (e.g., from consecutive newlines)
                all_lines.append("")
                continue

            current_line = []

            for word in words:
                # Try adding word to current line
                test_line = ' '.join(current_line + [word])
                width, _ = self.measure_text(draw, test_line, font, letter_spacing, "none")

                if width <= max_width:
                    current_line.append(word)
                else:
                    # Current line is full, start new line
                    if current_line:
                        all_lines.append(' '.join(current_line))
                        current_line = [word]
                    else:
                        # Single word too long, force it anyway
                        all_lines.append(word)

            # Add remaining words from this explicit line
            if current_line:
                all_lines.append(' '.join(current_line))

        return all_lines if all_lines else [""]

    def draw_text(
        self,
        draw: ImageDraw.ImageDraw,
        position: tuple[int, int],
        text: str,
        font: ImageFont.FreeTypeFont,
        color: str,
        letter_spacing: int = 0,
        transform: str = "none",
        max_width: int | None = None,
    ) -> None:
        """Draw text with optional letter spacing and wrapping.

        Args:
            draw: ImageDraw object
            position: (x, y) position
            text: Text to draw
            font: Font to use
            color: Text color
            letter_spacing: Character spacing in pixels
            transform: Text transformation
            max_width: Maximum width for wrapping (None = no wrapping)

        Example:
            >>> renderer = TextRenderer()
            >>> renderer.draw_text(draw, (100, 100), "Hello", font, "white", letter_spacing=5)
            >>> renderer.draw_text(draw, (100, 100), "Long text", font, "white", max_width=200)
        """
        # Handle text wrapping if max_width is specified
        if max_width is not None:
            lines = self.wrap_text(draw, text, font, max_width, letter_spacing, transform)
            x, y = position

            # Every line moves down by the same amount. (The height of a line's
            # own ink varies with its letters and leaves no gap between lines.)
            line_pitch = self._line_pitch(draw, font)

            for line in lines:
                self.draw_text(draw, (x, y), line, font, color, letter_spacing, "none", max_width=None)
                y += line_pitch
            return

        # Transform text
        transformed_text = TextTransformer.transform(text, transform)

        # Parse color
        text_color = self.color_parser.parse(color, strict=True)

        x, y = position

        if self._uses_spacing(transformed_text, letter_spacing):
            # Letter spacing: place each character individually
            for glyph_position, char in self._spaced_glyphs(
                draw, (x, y), transformed_text, font, letter_spacing
            ):
                draw.text(glyph_position, char, font=font, fill=text_color)
        else:
            # No special spacing
            draw.text((x, y), transformed_text, font=font, fill=text_color)

    def measure_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        font: ImageFont.FreeTypeFont,
        letter_spacing: int = 0,
        transform: str = "none",
        max_width: int | None = None,
    ) -> tuple[int, int]:
        """Measure text dimensions, with optional wrapping.

        Args:
            draw: ImageDraw object
            text: Text to measure
            font: Font to use
            letter_spacing: Character spacing in pixels
            transform: Text transformation
            max_width: Maximum width for wrapping (None = no wrapping)

        Returns:
            Tuple of (width, height) in pixels

        Example:
            >>> renderer = TextRenderer()
            >>> width, height = renderer.measure_text(draw, "Hello", font)
            >>> width, height = renderer.measure_text(draw, "Long text", font, max_width=200)
        """
        # Handle text wrapping if max_width is specified
        if max_width is not None:
            lines = self.wrap_text(draw, text, font, max_width, letter_spacing, transform)

            # Widest line; height is one line pitch per line break plus the
            # last line, matching how draw_text places the lines
            max_line_width = 0
            last_line_height = 0

            for line in lines:
                width, last_line_height = self.measure_text(draw, line, font, letter_spacing, "none", max_width=None)
                max_line_width = max(max_line_width, width)

            total_height = self._line_pitch(draw, font) * (len(lines) - 1) + last_line_height

            return (max_line_width, total_height)

        # Transform text
        transformed_text = TextTransformer.transform(text, transform)

        # Height is the same with or without letter spacing
        bbox = draw.textbbox((0, 0), transformed_text, font=font)

        if self._uses_spacing(transformed_text, letter_spacing):
            # Width of the widest line, laid out character by character
            width = max(
                self._spaced_offsets(draw, line, font, letter_spacing)[1]
                for line in transformed_text.split("\n")
            )
            return (width, bbox[3] - bbox[1])

        width = bbox[2] - bbox[0]
        height = bbox[3] - bbox[1]

        return (width, height)

    def text_bottom(
        self,
        draw: ImageDraw.ImageDraw,
        y: int,
        text: str,
        font: ImageFont.FreeTypeFont,
        letter_spacing: int = 0,
        transform: str = "none",
        max_width: int | None = None,
    ) -> int:
        """Get the y coordinate where drawn text ends.

        Args:
            draw: ImageDraw object
            y: Y position the text is drawn at
            text: Text to measure
            font: Font to use
            letter_spacing: Character spacing in pixels
            transform: Text transformation
            max_width: Maximum width for wrapping (None = no wrapping)

        Returns:
            Y coordinate of the bottom of the last line (y itself for empty text)
        """
        if max_width is not None:
            lines = self.wrap_text(draw, text, font, max_width, letter_spacing, transform)
        else:
            lines = TextTransformer.transform(text, transform).split("\n")

        if not any(line.strip() for line in lines):
            return y

        last_line_bottom = draw.textbbox((0, 0), lines[-1] or "x", font=font)[3]
        return y + self._line_pitch(draw, font) * (len(lines) - 1) + last_line_bottom

    def prepare_text_positions(
        self,
        draw: ImageDraw.ImageDraw,
        main_text: str,
        secondary_text: str,
        main_font: ImageFont.FreeTypeFont,
        secondary_font: ImageFont.FreeTypeFont,
        main_position: tuple[int, int],
        secondary_position: tuple[int, int],
        letter_spacing: int = 0,
        transform: str = "none",
        max_width: int | None = None,
    ) -> list[tuple[tuple[int, int], str, ImageFont.FreeTypeFont]]:
        """Prepare text positions for effects rendering.

        This creates a list of text positions that can be used by
        effects like shadows and outlines. Supports multi-line wrapped text.

        Args:
            draw: ImageDraw object
            main_text: Main text
            secondary_text: Secondary text
            main_font: Main font
            secondary_font: Secondary font
            main_position: Main text position
            secondary_position: Secondary text position
            letter_spacing: Character spacing
            transform: Text transformation
            max_width: Maximum width for wrapping (None = no wrapping)

        Returns:
            List of (position, text, font) tuples

        Example:
            >>> positions = renderer.prepare_text_positions(...)
        """
        positions = []

        # Handle wrapped text if max_width is specified
        if max_width is not None:
            # Wrap main text
            main_lines = self.wrap_text(draw, main_text, main_font, max_width, letter_spacing, transform)
            x, y = main_position
            line_pitch = self._line_pitch(draw, main_font)
            for line in main_lines:
                positions.extend(self._effect_positions(draw, (x, y), line, main_font, letter_spacing))
                y += line_pitch

            # Wrap secondary text
            secondary_lines = self.wrap_text(draw, secondary_text, secondary_font, max_width, letter_spacing, transform)
            x, y = secondary_position
            line_pitch = self._line_pitch(draw, secondary_font)
            for line in secondary_lines:
                positions.extend(self._effect_positions(draw, (x, y), line, secondary_font, letter_spacing))
                y += line_pitch

            return positions

        # No wrapping - original single-line logic
        # Transform text
        main_text_transformed = TextTransformer.transform(main_text, transform)
        secondary_text_transformed = TextTransformer.transform(secondary_text, transform)

        return (
            self._effect_positions(draw, main_position, main_text_transformed, main_font, letter_spacing)
            + self._effect_positions(draw, secondary_position, secondary_text_transformed, secondary_font, letter_spacing)
        )
