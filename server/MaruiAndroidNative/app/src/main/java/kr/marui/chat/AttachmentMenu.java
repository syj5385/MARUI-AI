package kr.marui.chat;

import android.graphics.Rect;
import android.view.*;

/** In-pane attachment actions. Only choosing a source opens Android's picker. */
final class AttachmentMenu implements ViewTreeObserver.OnPreDrawListener {
    private final Chat chat;
    private final ViewGroup body;
    private final View main, bar, media;
    private View anchor;
    private String topic = "";
    private final Rect bounds = new Rect();

    AttachmentMenu(Chat chat) {
        this.chat = chat;
        body = chat.view.findViewById(R.id.chatBody);
        main = anchor = body.findViewById(R.id.attach);
        bar = body.findViewById(R.id.attachMenu);
        media = bar.findViewById(R.id.attachMedia);
        main.setOnClickListener(v -> toggle(main, ""));
        media.setOnClickListener(v -> pick(true));
        bar.findViewById(R.id.attachFile).setOnClickListener(v -> pick(false));
    }

    void toggle(View source, String parent) {
        boolean same = source == anchor;
        if (dismiss() && same) return;
        anchor = source;
        topic = parent;
        chat.commands.dismiss();
        Appearance theme = chat.a.theme;
        theme.paint(bar);
        bar.setBackground(theme.shape(theme.bgSurface, 14, true));
        bar.setElevation(theme.dp(6));
        for (int id : new int[] {R.id.attachMedia, R.id.attachFile}) {
            if (bar.findViewById(id) instanceof android.widget.TextView item) {
                item.setTextColor(theme.textMain);
                item.setCompoundDrawableTintList(
                        android.content.res.ColorStateList.valueOf(theme.textMain));
            }
        }
        bar.setVisibility(View.VISIBLE);
        anchor.setSelected(true);
        update();
        body.getViewTreeObserver().addOnPreDrawListener(this);
    }

    void update() {
        if (bar.getVisibility() != View.VISIBLE) return;
        if (!anchor.isEnabled() || anchor.getVisibility() != View.VISIBLE) {
            dismiss();
            return;
        }
        boolean supported = chat.draft.model != null && chat.draft.model.optBoolean("image_input");
        media.setEnabled(supported);
        media.setAlpha(supported ? 1f : .4f);
        media.setTooltipText(supported ? media.getContentDescription() : "이미지 입력을 지원하는 모델이 필요합니다.");
    }

    @Override
    public boolean onPreDraw() {
        if (!anchor.isShown() || !anchor.isAttachedToWindow() ||
                (!topic.isEmpty() && !topic.equals(anchor.getTag(R.id.topicAttach)))) {
            dismiss();
            return true;
        }
        anchor.getDrawingRect(bounds);
        body.offsetDescendantRectToMyCoords(anchor, bounds);
        bar.setX(Math.max(0, Math.min(bounds.left, body.getWidth() - bar.getWidth())));
        bar.setY(Math.max(0, bounds.top - bar.getHeight() - chat.a.theme.dp(4)));
        return true;
    }

    private void pick(boolean photo) {
        if (photo && !media.isEnabled()) return;
        String destination = topic;
        if (dismiss()) chat.a.media.pick(chat, photo, destination);
    }

    boolean dismiss() {
        if (bar.getVisibility() != View.VISIBLE) return false;
        body.getViewTreeObserver().removeOnPreDrawListener(this);
        bar.setVisibility(View.GONE);
        anchor.setSelected(false);
        anchor = main;
        topic = "";
        return true;
    }

    void outside(MotionEvent event) {
        if (bar.getVisibility() != View.VISIBLE) return;
        int x = (int) event.getX(), y = (int) event.getY();
        if (bar.getGlobalVisibleRect(bounds) && bounds.contains(x, y)) return;
        if (anchor.getGlobalVisibleRect(bounds) && bounds.contains(x, y)) return;
        dismiss();
    }
}
