package kr.marui.chat;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.Layout;
import android.util.AttributeSet;
import android.view.*;
import android.widget.*;

import org.commonmark.ext.gfm.tables.*;
import org.commonmark.node.Node;

import java.util.*;

/** One horizontal scroll range for the entire table. Columns never depend on the screen width. */
public final class MarkdownTable extends HorizontalScrollView {
    private int[] preferred, minimum, widths;
    private LinearLayout grid;

    public MarkdownTable(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    void bind(MainActivity a, TableBlock block, int size) {
        grid = findViewById(R.id.markdownGrid);
        Appearance t = a.theme;
        GradientDrawable line = new GradientDrawable();
        line.setSize(-1, Math.max(1, t.dp(.6f)));
        line.setColor(t.border);
        grid.setDividerDrawable(line);
        LayoutInflater inflater = a.getLayoutInflater();
        List<TableCell.Alignment> alignments = new ArrayList<>();
        for (Node section = block.getFirstChild(); section != null; section = section.getNext()) {
            for (Node row = section.getFirstChild(); row != null; row = row.getNext()) {
                boolean header = section instanceof TableHead;
                if (header) {
                    for (Node cell = row.getFirstChild(); cell != null; cell = cell.getNext())
                        alignments.add(((TableCell) cell).getAlignment());
                    preferred = new int[alignments.size()];
                    minimum = new int[alignments.size()];
                    widths = new int[alignments.size()];
                }
                LinearLayout strip =
                        (LinearLayout) inflater.inflate(R.layout.markdown_row, grid, false);
                grid.addView(strip);
                Node cell = row.getFirstChild();
                for (int col = 0; col < preferred.length; col++) {
                    TextView v = (TextView) inflater.inflate(R.layout.markdown_cell, strip, false);
                    MarkdownBlocks.style(a, v, size);
                    if (header) v.setTypeface(t.face, Typeface.BOLD);
                    TableCell.Alignment align = alignments.get(col);
                    v.setGravity(
                            Gravity.CENTER_VERTICAL
                                    | (align == TableCell.Alignment.RIGHT
                                            ? Gravity.END
                                            : align == TableCell.Alignment.CENTER
                                                    ? Gravity.CENTER_HORIZONTAL
                                                    : Gravity.START));
                    if (cell != null) {
                        a.markdown.setParsedMarkdown(v, a.markdown.render(cell));
                        cell = cell.getNext();
                    }
                    int padding = v.getPaddingLeft() + v.getPaddingRight();
                    int measured =
                            (int) Math.ceil(Layout.getDesiredWidth(v.getText(), v.getPaint()))
                                    + padding
                                    + t.dp(2);
                    int natural =
                            Math.max(
                                    t.dp(48),
                                    Math.min(
                                            measured,
                                            Math.max(t.dp(260), (int) (v.getTextSize() * 13))));
                    boolean compact =
                            v.getText().toString().matches("[+−₩$0-9.,:/%() \\-]+[원건명개]?");
                    int floor =
                            Math.min(
                                    natural,
                                    (int) (v.getTextSize() * (compact ? 11 : 4)) + padding);
                    preferred[col] = Math.max(preferred[col], natural);
                    minimum[col] = Math.max(minimum[col], floor);
                    strip.addView(v);
                }
            }
        }
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        if (preferred != null) {
            int viewport = MeasureSpec.getSize(widthSpec) - getPaddingLeft() - getPaddingRight();
            int full = 0, floor = 0;
            for (int i = 0; i < preferred.length; i++) {
                full += preferred[i];
                floor += minimum[i];
            }
            int remaining = Math.max(viewport, floor);
            boolean fits = viewport >= full;
            int flex = full - floor;
            for (int i = 0; i < preferred.length; i++) {
                int grow = preferred[i] - minimum[i];
                int width =
                        fits
                                ? preferred[i] + (remaining - full) / (preferred.length - i)
                                : minimum[i]
                                        + (flex > 0
                                                ? Math.round(
                                                        (remaining - floor) * (float) grow / flex)
                                                : 0);
                widths[i] = width;
                remaining -= width;
                floor -= minimum[i];
                full -= preferred[i];
                flex -= grow;
            }
            for (int j = 0; j < grid.getChildCount(); j++) {
                LinearLayout row = (LinearLayout) grid.getChildAt(j);
                for (int i = 0; i < widths.length; i++) {
                    View v = row.getChildAt(i);
                    if (v.getLayoutParams().width != widths[i]) {
                        v.getLayoutParams().width = widths[i];
                        v.forceLayout();
                        row.forceLayout();
                        grid.forceLayout();
                    }
                }
            }
        }
        super.onMeasure(widthSpec, heightSpec);
    }
}
