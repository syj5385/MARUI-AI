package kr.marui.chat;

import android.content.Context;
import android.graphics.*;
import android.text.*;
import android.text.style.BackgroundColorSpan;
import android.text.style.ClickableSpan;
import android.util.AttributeSet;
import android.view.*;
import android.widget.*;
import androidx.recyclerview.widget.RecyclerView;
import java.text.BreakIterator;
import java.util.ArrayList;

/** One selectable range across the rendered text and horizontally scrollable cells of an answer. */
public final class AnswerSelection extends LinearLayout {
    private static final class Part {
        final TextView view;
        final int start, end;
        final BackgroundColorSpan mark;
        final int[] xy = new int[2];
        Part(TextView view, int start, int color) {
            this.view=view;
            this.start=start;
            end=start+view.length();
            mark=new BackgroundColorSpan((color & 0xffffff) | 0x55000000);
        }
    }

    private MainActivity activity;
    private RecyclerView list;
    private String turn="", text="";
    private final ArrayList<Part> parts=new ArrayList<>();
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final int[] xy=new int[2];
    private final Rect visible=new Rect();
    private int anchor, cursor, down, slop;
    private float x,y,startX,startY;
    private boolean tracking, mouse, dragging, moved;
    private ActionMode menu;
    private MarkdownTable table;
    private boolean sliding;
    private int initialScroll;

    public AnswerSelection(Context context,AttributeSet attrs) {
        super(context,attrs);
        slop=ViewConfiguration.get(context).getScaledTouchSlop();
    }

    void bind(MainActivity a, RecyclerView history, String id, String raw, int size) {
        boolean keep=activity!=null && activity.selection==this && !id.isEmpty() && id.equals(turn);
        if (!keep) clear();
        activity=a;
        list=history;
        turn=id;
        paint.setColor(a.theme.primary);
        MarkdownBlocks.bind(a,this,raw,size);
        parts.clear();
        StringBuilder out=new StringBuilder();
        collect(this,out);
        String updated=out.toString();
        if (keep && !updated.startsWith(text)) clear();
        text=updated;
        if (activity.selection==this) highlight();
    }

    private void collect(View child,StringBuilder out) {
        if (child.getVisibility()==GONE) return;
        if (child instanceof TextView v) {
            if (!parts.isEmpty()) {
                TextView prev=parts.get(parts.size()-1).view;
                if (v.getParent()==prev.getParent() && v.getParent()!=this) out.append('\t');
                else if (v.getParent()!=this && prev.getParent()!=this) out.append('\n');
                else out.append("\n\n");
            }
            if (!(v.getText() instanceof Spannable)) v.setText(v.getText(), TextView.BufferType.SPANNABLE);
            parts.add(new Part(v,out.length(),activity.theme.primary));
            out.append(v.getText());
        } else if (child instanceof ViewGroup group) {
            for (int i=0;i<group.getChildCount();i++) collect(group.getChildAt(i),out);
        }
    }

    boolean contains(MotionEvent e) {
        getLocationOnScreen(xy);
        return e.getRawX()>=xy[0] && e.getRawX()<xy[0]+getWidth()
                && e.getRawY()>=xy[1] && e.getRawY()<xy[1]+getHeight();
    }

    // Screen coordinates remain stable as the list follows a handle past the edge.
    private int hit(float px,float py,boolean exact) {
        int best=-1;
        double distance=Double.MAX_VALUE;
        for (Part p:parts) {
            TextView v=p.view;
            if (v.getLayout()==null || !v.getLocalVisibleRect(visible)) continue;
            v.getLocationOnScreen(p.xy);
            float lx=px-p.xy[0], ly=py-p.xy[1];
            float dx=Math.max(0,Math.max(visible.left-lx,lx-visible.right));
            float dy=Math.max(0,Math.max(visible.top-ly,ly-visible.bottom));
            double d=dx*dx+dy*dy;
            if (d>=distance || exact && d>0) continue;
            Layout layout=v.getLayout();
            int line=layout.getLineForVertical((int)ly-v.getTotalPaddingTop()+v.getScrollY());
            float tx=lx-v.getTotalPaddingLeft()+v.getScrollX();
            if (exact && (tx<layout.getLineLeft(line) || tx>layout.getLineRight(line))) continue;
            best=p.start+v.getOffsetForPosition(lx,ly);
            distance=d;
            if (d==0) break;
        }
        return best;
    }

    private int left() { return Math.min(anchor,cursor); }
    private int right() { return Math.max(anchor,cursor); }
    String selected() { return text.substring(left(),right()); }

    void copy() {
        if (left()!=right()) activity.copy(selected());
        clear();
    }

    private void highlight() {
        for (Part p:parts) {
            if (!(p.view.getText() instanceof Spannable s)) continue;
            int l=Math.max(left(),p.start),r=Math.min(right(),p.end);
            if (l<r) s.setSpan(p.mark,l-p.start,r-p.start,Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            else s.removeSpan(p.mark);
        }
        invalidate();
        if (menu!=null) menu.invalidateContentRect();
    }

    void clear() {
        stop();
        anchor=cursor=0;
        if (activity!=null && activity.selection==this) {
            activity.selection=null;
            highlight();
        }
        hideMenu();
    }

    private void stop() {
        removeCallbacks(hold);
        removeCallbacks(edge);
        if (tracking && getParent()!=null) getParent().requestDisallowInterceptTouchEvent(false);
        tracking=dragging=sliding=false;
        table=null;
    }

    private void hideMenu() {
        ActionMode old=menu;
        menu=null;
        if (old!=null) old.finish();
    }

    @Override protected void onDetachedFromWindow() {
        clear();
        super.onDetachedFromWindow();
    }

    private Point handle(int index) {
        for (Part p:parts) {
            if (index<p.start || index>p.end || p.view.getLayout()==null) continue;
            TextView v=p.view;
            Layout l=v.getLayout();
            int offset=index-p.start;
            v.getLocationOnScreen(p.xy);
            return new Point(p.xy[0]+v.getTotalPaddingLeft()+(int)l.getPrimaryHorizontal(offset)-v.getScrollX(),
                    p.xy[1]+v.getTotalPaddingTop()+l.getLineBottom(l.getLineForOffset(offset))-v.getScrollY());
        }
        return null;
    }

    @Override protected void dispatchDraw(Canvas canvas) {
        super.dispatchDraw(canvas);
        if (anchor==cursor || mouse) return;
        getLocationOnScreen(xy);
        for (Point h:new Point[]{handle(left()),handle(right())})
            if (h!=null) canvas.drawCircle(h.x-xy[0],h.y-xy[1],activity.theme.dp(6),paint);
    }

    private boolean near(Point h) {
        return h!=null && Math.hypot(h.x-x,h.y-y)<=activity.theme.dp(20);
    }

    private void begin() {
        if (activity.selection!=null && activity.selection!=this) activity.selection.clear();
        activity.selection=this;
        dragging=true;
        getParent().requestDisallowInterceptTouchEvent(true);
        hideMenu();
    }

    private final Runnable hold=()->{
        if (!tracking || moved || down<0 || text.isEmpty()) return;
        begin();
        performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
        BreakIterator words=BreakIterator.getWordInstance();
        words.setText(text);
        int pos=Math.min(down,text.length()-1);
        anchor=Math.max(0,words.preceding(pos+1));
        cursor=words.following(pos);
        if (cursor<0) cursor=text.length();
        highlight();
    };

    private void extend() {
        int offset=hit(x,y,false);
        if (offset>=0 && offset!=cursor) {
            cursor=offset;
            highlight();
        }
    }

    private final Runnable edge=new Runnable() {
        @Override public void run() {
            if (!dragging || !moved || list==null) return;
            list.getLocationOnScreen(xy);
            int band=activity.theme.dp(40);
            int sign=y<xy[1]+list.getPaddingTop()+band ? -1 :
                    y>xy[1]+list.getHeight()-list.getPaddingBottom()-band ? 1 : 0;
            if (sign==0 || !list.canScrollVertically(sign)) return;
            getLocationOnScreen(xy);
            if (sign<0 && xy[1]>=y || sign>0 && xy[1]+getHeight()<=y) return;
            list.scrollBy(0,sign*activity.theme.dp(9));
            extend();
            postOnAnimation(this);
        }
    };

    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        if (activity==null || parts.isEmpty()) return super.dispatchTouchEvent(e);
        int action=e.getActionMasked();
        x=e.getRawX(); y=e.getRawY();
        if (action==MotionEvent.ACTION_DOWN) {
            mouse=e.isFromSource(InputDevice.SOURCE_MOUSE) || e.getToolType(0)==MotionEvent.TOOL_TYPE_MOUSE;
            if (mouse && !e.isButtonPressed(MotionEvent.BUTTON_PRIMARY)) return super.dispatchTouchEvent(e);
            moved=false;
            startX=x; startY=y;
            if (anchor!=cursor) {
                boolean first=near(handle(left())), last=near(handle(right()));
                if (!mouse && (first || last)) {
                    tracking=true;
                    int fixed=first?right():left();
                    cursor=first?left():right();
                    anchor=fixed;
                    begin();
                    return true;
                }
                clear();
            }
            down=hit(x,y,true);
            if (down<0) return super.dispatchTouchEvent(e);
            tracking=true;
            if (!mouse) {
                for (int i=0;i<getChildCount();i++) {
                    if (!(getChildAt(i) instanceof MarkdownTable grid)) continue;
                    grid.getLocationOnScreen(xy);
                    if (y>=xy[1] && y<xy[1]+grid.getHeight()) {
                        table=grid;
                        initialScroll=grid.getScrollX();
                        break;
                    }
                }
            }
            if (mouse) {
                begin();
                anchor=cursor=down;
            } else postDelayed(hold,ViewConfiguration.getLongPressTimeout());
            return true;
        }
        if (!tracking) return super.dispatchTouchEvent(e);
        if (action==MotionEvent.ACTION_CANCEL || action==MotionEvent.ACTION_POINTER_DOWN) {
            clear();
            return true;
        }
        if (action==MotionEvent.ACTION_MOVE) {
            if (!moved && Math.hypot(x-startX,y-startY)>(mouse?1:slop)) {
                moved=true;
                removeCallbacks(hold);
                if (!dragging && table!=null && Math.abs(x-startX)>Math.abs(y-startY)) {
                    sliding=true;
                    getParent().requestDisallowInterceptTouchEvent(true);
                }
            }
            if (sliding) table.scrollTo(initialScroll+Math.round(startX-x),0);
            if (dragging && moved) {
                extend();
                removeCallbacks(edge);
                postOnAnimation(edge);
            }
        } else if (action==MotionEvent.ACTION_UP) {
            boolean tap=!moved && (!dragging || mouse);
            if (dragging && moved) extend();
            stop();
            if (tap) {
                clear();
                for (Part p:parts) if (down>=p.start && down<p.end && p.view.getText() instanceof Spanned s) {
                    ClickableSpan[] links=s.getSpans(down-p.start,down-p.start+1,ClickableSpan.class);
                    if (links.length>0) links[0].onClick(p.view);
                    break;
                }
            } else if (anchor!=cursor) showMenu();
            else clear();
        }
        return true;
    }

    private void showMenu() {
        menu=startActionMode(new ActionMode.Callback2() {
            @Override public boolean onCreateActionMode(ActionMode mode, Menu m) {
                m.add(0,android.R.id.copy,0,android.R.string.copy).setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS);
                m.add(0,android.R.id.selectAll,1,android.R.string.selectAll);
                return true;
            }
            @Override public boolean onPrepareActionMode(ActionMode mode, Menu m) { return false; }
            @Override public boolean onActionItemClicked(ActionMode mode,MenuItem item) {
                if (item.getItemId()==android.R.id.copy) copy();
                else { anchor=0; cursor=text.length(); highlight(); }
                return true;
            }
            @Override public void onDestroyActionMode(ActionMode mode) {
                if (menu==mode) { menu=null; clear(); }
            }
            @Override public void onGetContentRect(ActionMode mode, View v, Rect out) {
                Point h=handle(cursor);
                if (h==null) { v.getLocalVisibleRect(out); return; }
                getLocationOnScreen(xy);
                out.set(h.x-xy[0],h.y-xy[1]-activity.theme.dp(25),h.x-xy[0]+1,h.y-xy[1]);
            }
        },ActionMode.TYPE_FLOATING);
    }
}
