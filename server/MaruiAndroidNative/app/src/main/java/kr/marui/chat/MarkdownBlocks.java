package kr.marui.chat;

import android.os.Build;
import android.text.*;
import android.text.method.LinkMovementMethod;
import android.view.View;
import android.widget.*;

import io.noties.markwon.*;

import org.commonmark.ext.gfm.tables.*;
import org.commonmark.parser.Parser;

import java.util.*;

/**
 * Keep the parser's nesting, escaped pipes, inline styles and fenced code handling. Table markers
 * split the rendered text before it reaches TextView's line layout.
 */
final class MarkdownBlocks extends AbstractMarkwonPlugin {
    @Override
    public void configureParser(Parser.Builder builder) {
        builder.extensions(Collections.singletonList(TablesExtension.create()));
    }

    @Override
    public void configureVisitor(MarkwonVisitor.Builder builder) {
        builder.on(
                TableBlock.class,
                (visitor, table) -> {
                    visitor.blockStart(table);
                    visitor.builder().append("\uFFFC", table);
                    visitor.blockEnd(table);
                });
        builder.on(TableCell.class, (visitor, cell) -> visitor.visitChildren(cell));
    }

    static void style(MainActivity a, TextView view, int size) {
        Appearance t = a.theme;
        t.paint(view);
        view.setTextSize(size);
        view.setIncludeFontPadding(true);
        if (Build.VERSION.SDK_INT >= 28) view.setFallbackLineSpacing(true);
        view.setLetterSpacing(.018f);
        view.setLineSpacing(t.dp(1), 1.17f);
        if (Build.VERSION.SDK_INT >= 29)
            view.setBreakStrategy(android.graphics.text.LineBreaker.BREAK_STRATEGY_HIGH_QUALITY);
        if (Build.VERSION.SDK_INT >= 33)
            view.setLineBreakWordStyle(
                    android.graphics.text.LineBreakConfig.LINE_BREAK_WORD_STYLE_PHRASE);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        view.setMovementMethod(LinkMovementMethod.getInstance());
    }

    static void add(MainActivity a, LinearLayout parent, String raw, int size) {
        LinearLayout container =
                (LinearLayout) a.getLayoutInflater().inflate(R.layout.view_markdown, parent, false);
        parent.addView(container);
        bind(a, container, raw, size);
    }

    static void bind(MainActivity a, LinearLayout container, String raw, int size) {
        TextView first = (TextView) container.getChildAt(0);
        container.removeViews(1, container.getChildCount() - 1);
        // The first selectable paragraph is reused when a transcript row is rebound.
        first.scrollTo(0, 0);
        first.setText("");
        first.setVisibility(View.GONE);
        style(a, first, size);
        if (raw.isEmpty()) return;
        try {
            if (raw.length() <= 65536) {
                Spanned text = a.markdown.toMarkdown(raw);
                TableBlock[] tables = text.getSpans(0, text.length(), TableBlock.class);
                Arrays.sort(tables, Comparator.comparingInt(text::getSpanStart));
                // Very large grids (including sparse rows) should not create thousands
                // of selectable Android views on the UI thread. Preserve the source instead.
                int cells = 0;
                for (TableBlock table : tables) {
                    int columns = 0;
                    for (var section = table.getFirstChild();
                            section != null;
                            section = section.getNext()) {
                        for (var row = section.getFirstChild(); row != null; row = row.getNext()) {
                            if (columns == 0)
                                for (var cell = row.getFirstChild();
                                        cell != null;
                                        cell = cell.getNext()) columns++;
                            cells += columns;
                            if (cells > 1500) {
                                first.setVisibility(View.VISIBLE);
                                first.setText(raw);
                                return;
                            }
                        }
                    }
                }
                int start = 0;
                for (TableBlock table : tables) {
                    paragraph(a, container, text, start, text.getSpanStart(table), size);
                    MarkdownTable view =
                            (MarkdownTable)
                                    a.getLayoutInflater()
                                            .inflate(R.layout.markdown_table, container, false);
                    view.bind(a, table, size);
                    container.addView(view);
                    start = text.getSpanEnd(table);
                }
                paragraph(a, container, text, start, text.length(), size);
                return;
            }
        } catch (RuntimeException malformed) {
            container.removeViews(1, container.getChildCount() - 1);
        }
        first.setVisibility(View.VISIBLE);
        first.setText(raw);
    }

    private static void paragraph(
            MainActivity a, LinearLayout container, Spanned text, int start, int end, int size) {
        while (start < end && text.charAt(start) == '\n') start++;
        while (start < end && text.charAt(end - 1) == '\n') end--;
        if (start == end) return;
        TextView view = (TextView) container.getChildAt(0);
        if (container.getChildCount() > 1) {
            view = (TextView) a.getLayoutInflater().inflate(R.layout.item_text, container, false);
            view.setTextIsSelectable(true);
            style(a, view, size);
            container.addView(view);
        }
        // Leave room for the ink of bold fallback glyphs at the first line's upper edge.
        view.setPadding(view.getPaddingLeft(), Math.max(view.getPaddingTop(), a.theme.dp(2)),
                view.getPaddingRight(), view.getPaddingBottom());
        view.setVisibility(View.VISIBLE);
        a.markdown.setParsedMarkdown(view, new SpannableStringBuilder(text, start, end));
    }
}
