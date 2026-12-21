package kr.marui.chat;

import android.graphics.Typeface;
import android.text.*;
import android.text.style.*;

import java.util.regex.*;

final class Markdown {
    static final Pattern INLINE =
            Pattern.compile(
                    "(!?)\\[([^\\]]+)]\\((https?://[^\\s)]+)\\)|\\*\\*(.+?)\\*\\*|"
                            + "\\x60([^\\x60]+)\\x60");

    static CharSequence display(String raw) {
        if (raw.length() > 65536) return raw;
        SpannableStringBuilder out = new SpannableStringBuilder();
        boolean code = false;
        for (String line : raw.split("\n", -1)) {
            if (line.startsWith("\u0060\u0060\u0060")) {
                code = !code;
                continue;
            }
            if (out.length() > 0) out.append('\n');
            if (code) {
                append(out, line, new TypefaceSpan("monospace"));
                continue;
            }
            boolean heading = line.matches("^#{1,6} .*");
            int begin = out.length();
            if (heading) line = line.replaceFirst("^#{1,6} ", "");
            line = line.replaceFirst("^[-*] ", "• ");
            Matcher m = INLINE.matcher(line);
            int from = 0;
            while (m.find()) {
                out.append(line.substring(from, m.start()));
                if (m.group(2) != null)
                    append(out, m.group(2), m.group(1).isEmpty() ? new URLSpan(m.group(3)) : null);
                else if (m.group(4) != null) append(out, m.group(4), new StyleSpan(Typeface.BOLD));
                else append(out, m.group(5), new TypefaceSpan("monospace"));
                from = m.end();
            }
            out.append(line.substring(from));
            if (heading && out.length() > begin) {
                out.setSpan(new StyleSpan(Typeface.BOLD), begin, out.length(), 33);
                out.setSpan(new RelativeSizeSpan(1.14f), begin, out.length(), 33);
            }
        }
        return out;
    }

    static void append(SpannableStringBuilder out, String s, Object span) {
        int start = out.length();
        out.append(s);
        if (span != null) out.setSpan(span, start, out.length(), 33);
    }
}
