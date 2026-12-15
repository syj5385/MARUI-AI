package com.home.edjooyyjunmarui.ai

import android.graphics.Typeface
import android.text.Spannable
import android.text.SpannableStringBuilder
import android.text.style.BackgroundColorSpan
import android.text.style.ForegroundColorSpan
import android.text.style.RelativeSizeSpan
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette

object MarkdownRenderer {

    /**
     * Renders common LLM Markdown (headings, bold, italic, inline code, code blocks,
     * bullet lists, links) into styled Android Spannable text for TextView.
     */
    fun render(markdown: String, palette: MaruiPalette): CharSequence {
        val sb = SpannableStringBuilder()
        val lines = markdown.replace("\r\n", "\n").split("\n")
        var inCodeBlock = false

        lines.forEachIndexed { index, rawLine ->
            val trimmed = rawLine.trim()
            if (trimmed.startsWith("```")) {
                inCodeBlock = !inCodeBlock
                if (!inCodeBlock && index < lines.lastIndex) {
                    sb.append("\n")
                }
                return@forEachIndexed
            }

            if (sb.isNotEmpty() && sb.last() != '\n') {
                sb.append("\n")
            }

            if (inCodeBlock) {
                val start = sb.length
                sb.append("  ").append(rawLine)
                val end = sb.length
                sb.setSpan(TypefaceSpan("monospace"), start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                sb.setSpan(RelativeSizeSpan(0.90f), start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                sb.setSpan(BackgroundColorSpan(palette.surfaceVariant), start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                return@forEachIndexed
            }

            // Horizontal rule
            if (trimmed == "---" || trimmed == "***" || trimmed == "___") {
                val start = sb.length
                sb.append("──────────")
                sb.setSpan(ForegroundColorSpan(palette.textMuted), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                return@forEachIndexed
            }

            // Headings (#, ##, ###)
            val headingMatch = Regex("^(#{1,4})\\s+(.+)$").matchEntire(trimmed)
            if (headingMatch != null) {
                val level = headingMatch.groupValues[1].length
                val content = headingMatch.groupValues[2]
                val start = sb.length
                appendInlineMarkdown(sb, content, palette)
                val end = sb.length
                val scale = when (level) {
                    1 -> 1.24f
                    2 -> 1.16f
                    3 -> 1.10f
                    else -> 1.05f
                }
                sb.setSpan(StyleSpan(Typeface.BOLD), start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                sb.setSpan(RelativeSizeSpan(scale), start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                return@forEachIndexed
            }

            // Bullet list (- item or * item)
            val bulletMatch = Regex("^(\\s*)[-*•]\\s+(.+)$").matchEntire(rawLine)
            if (bulletMatch != null) {
                val indent = if (bulletMatch.groupValues[1].length >= 2) "    " else "  "
                sb.append(indent).append("• ")
                appendInlineMarkdown(sb, bulletMatch.groupValues[2], palette)
                return@forEachIndexed
            }

            // Blockquote (> text)
            if (trimmed.startsWith("> ")) {
                val start = sb.length
                sb.append("│ ")
                appendInlineMarkdown(sb, trimmed.removePrefix("> "), palette)
                sb.setSpan(ForegroundColorSpan(palette.textSecondary), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                return@forEachIndexed
            }

            // Normal paragraph line
            appendInlineMarkdown(sb, rawLine, palette)
        }

        return sb
    }

    private fun appendInlineMarkdown(
        sb: SpannableStringBuilder,
        line: String,
        palette: MaruiPalette
    ) {
        // Match links [label](url), inline code `code`, bold **text**, italic *text*
        val pattern = Regex(
            """\[([^\]]+)]\(([^)]+)\)|`([^`]+)`|\*\*([^*]+)\*\*|__([^_]+)__|\*([^*]+)\*"""
        )
        var cursor = 0
        for (match in pattern.findAll(line)) {
            if (match.range.first > cursor) {
                sb.append(line.substring(cursor, match.range.first))
            }
            val start = sb.length
            when {
                match.groups[1] != null -> {
                    sb.append(match.groupValues[1])
                    sb.setSpan(ForegroundColorSpan(palette.assistantAccent), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                }
                match.groups[3] != null -> {
                    sb.append(" ").append(match.groupValues[3]).append(" ")
                    sb.setSpan(TypefaceSpan("monospace"), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                    sb.setSpan(BackgroundColorSpan(palette.surfaceVariant), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                    sb.setSpan(RelativeSizeSpan(0.92f), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                }
                match.groups[4] != null || match.groups[5] != null -> {
                    val boldText = match.groupValues[4].ifEmpty { match.groupValues[5] }
                    sb.append(boldText)
                    sb.setSpan(StyleSpan(Typeface.BOLD), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                }
                match.groups[6] != null -> {
                    sb.append(match.groupValues[6])
                    sb.setSpan(StyleSpan(Typeface.ITALIC), start, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
                }
            }
            cursor = match.range.last + 1
        }
        if (cursor < line.length) {
            sb.append(line.substring(cursor))
        }
    }

    /**
     * Cleans Markdown syntax, Unicode emojis, and common emoticons so TTS reads natural speech only.
     */
    fun stripForTts(raw: String): String {
        var text = raw
        // Convert markdown links [label](url) -> label
        text = text.replace(Regex("""\[([^\]]+)]\([^)]+\)"""), "$1")
        // Remove parenthesized text (...) and full-width （...）
        val parenRegex = Regex("""\([^()]*\)|（[^（）]*）""")
        while (parenRegex.containsMatchIn(text)) {
            text = text.replace(parenRegex, " ")
        }
        // Remove raw URLs
        text = text.replace(Regex("""https?://\S+"""), "")
        // Remove markdown code fences & inline formatting symbols
        text = text.replace(Regex("""```[\s\S]*?```"""), " ")
        text = text.replace(Regex("""[*#`_~>|]"""), " ")
        // Remove bullet markers at start of line
        text = text.replace(Regex("""(?m)^\s*[-•]\s+"""), "")
        // Remove common ASCII emoticons (^^, :), :-), :D, :(, ;), T_T, ^_^)
        text = text.replace(Regex("""(\^\^|\^_\^|\^\.\^|:-?\)|:-?\(|:-?D|;-?\)|T_T|ㅠ_ㅠ|ㅜ_ㅜ)"""), " ")
        // Remove Unicode emojis, pictographs, dingbats, variation selectors, ZWJ
        text = removeEmojis(text)
        // Collapse extra whitespace
        return text.replace(Regex("""\s+"""), " ").trim()
    }

    private fun removeEmojis(input: String): String {
        val out = StringBuilder(input.length)
        var i = 0
        while (i < input.length) {
            val cp = input.codePointAt(i)
            val charCount = Character.charCount(cp)
            if (!isEmojiCodePoint(cp)) {
                out.appendCodePoint(cp)
            }
            i += charCount
        }
        return out.toString()
    }

    private fun isEmojiCodePoint(cp: Int): Boolean =
        cp in 0x1F000..0x1FAFF || // Emoticons, pictographs, transport, symbols, supplemental
            cp in 0x2600..0x27BF || // Misc symbols & Dingbats (☀, ✅, ✨, ❤, etc.)
            cp in 0x2300..0x23FF || // Misc technical (⌚, ⏰, etc.)
            cp in 0x2B00..0x2BFF || // Arrows / stars (⭐, etc.)
            cp == 0xFE0E || cp == 0xFE0F || // Variation selectors
            cp == 0x200D || // Zero-width joiner
            cp == 0x20E3    // Combining enclosing keycap (1️⃣, 2️⃣, etc.)
}
