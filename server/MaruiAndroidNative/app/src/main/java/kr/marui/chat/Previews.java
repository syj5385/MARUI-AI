package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

/** Per-pane ownership. Keep a card alive through row rebinding and theme changes. */
final class Previews {
    final Chat chat;
    final Set<String> opened = new HashSet<>();
    final Map<String, Card> cache = new LinkedHashMap<>(12, .75f, true);

    Previews(Chat chat) {
        this.chat = chat;
    }

    void mount(LinearLayout parent, JSONObject file) {
        mount(parent, file, "");
    }

    void mount(LinearLayout parent, JSONObject file, String created) {
        String path = str(file, "url"), kind = str(file, "preview");
        if (!Gateway.artifact(path) || file.optBoolean("preview_unavailable")) return;
        switch (kind) {
            case "audio", "video" -> attach(parent, file, "media");
            case "ui" -> attach(parent, file, "html", created);
            case "interactive" -> {
                if (str(file, "name").equals("secure-input.marui.json")) {
                    attach(parent, file, "secure");
                    return;
                }
                if (!file.optBoolean("tool_stream") || file.optBoolean("preview_has_html"))
                    attach(parent, file, "html", created);
                if (file.optBoolean("tool_stream") || file.optBoolean("has_stream"))
                    attach(parent, file, "live");
            }
        }
    }

    void attach(LinearLayout parent, JSONObject file, String kind) {
        attach(parent, file, kind, "");
    }

    private void attach(LinearLayout parent, JSONObject file, String kind, String created) {
        String key = kind + ":" + str(file, "url");
        Card card =
                cache.computeIfAbsent(
                        key,
                        k ->
                                switch (kind) {
                                    case "secure" -> new SecurePreview(this, file);
                                    case "media" -> new VideoPreview(this, file);
                                    case "html" -> new HtmlPreview(this, file);
                                    default -> new LivePreview(this, file);
                                });
        if (card instanceof HtmlPreview && (this != chat.transcript.previews || file.optBoolean("tool_stream") || file.optBoolean("external_card")))
            opened.add(card.path);
        if (card instanceof HtmlPreview html) html.setCreated(created);
        card.mount(parent);
    }

    void activeTurn(LinearLayout parent, String path) {
        Card card = cache.get("live:" + path);
        if (card != null) card.mount(parent);
    }

    void finishTurn(String path) {
        Card card = cache.remove("live:" + path);
        if (card != null) card.dispose();
    }

    void pause() {
        for (Card card : cache.values()) card.pause();
    }

    void resume() {
        for (Card card : cache.values()) if (card.visible()) card.resume();
    }

    void clear() {
        opened.clear();
        for (Card card : new ArrayList<>(cache.values())) card.dispose();
        cache.clear();
    }

    void trim() {
        int cached = 0;
        List<Card> cards = new ArrayList<>(cache.values());
        Collections.reverse(cards);
        for (Card card : cards)
            if (!card.root.isAttachedToWindow() && !card.visible() && ++cached > 3) {
                cache.values().remove(card);
                card.dispose();
            }
    }

    abstract static class Card {
        final Previews owner;
        final MainActivity a;
        final Gateway api;
        final JSONObject file;
        final String path;
        final PreviewLayout root;
        final LinearLayout inline, body;
        final Button play;
        final TextView status;
        final String name;
        Page expanded;
        boolean disposed;

        Card(Previews owner, JSONObject file) {
            this(owner, file, false);
        }

        Card(Previews owner, JSONObject file, boolean naturalHeight) {
            this.owner = owner;
            this.file = file;
            path = str(file, "url");
            name = str(file, "name", "미리보기");
            a = owner.chat.a;
            api = a.api;
            root =
                    (PreviewLayout)
                            a.getLayoutInflater()
                                    .inflate(
                                            R.layout.item_preview,
                                            owner.chat.view.findViewById(R.id.composer),
                                            false);
            root.setSaveFromParentEnabled(false);
            body = root.findViewById(R.id.previewBody);
            status = root.findViewById(R.id.previewStatus);
            play = root.findViewById(R.id.previewPlay);
            root.chat = owner.chat;
            root.bounded = !"secure-input.marui.json".equals(name);
            root.naturalHeight = naturalHeight;
            if (root.bounded && !naturalHeight) {
                // Keep 펼치기 outside the scrolling area, even for very tall HTML.
                inline = new LinearLayout(a);
                inline.setOrientation(LinearLayout.VERTICAL);
                androidx.core.widget.NestedScrollView scroll = new androidx.core.widget.NestedScrollView(a);
                scroll.addView(inline, -1, -2);
                for (View child : new View[]{body, status, play}) {
                    root.removeView(child);
                    inline.addView(child);
                }
                root.addView(scroll, -1, -2);
            } else {
                inline = root;
            }
            root.findViewById(R.id.previewExpand).setContentDescription(name + " 펼치기");
            MainActivity.click(root, R.id.previewExpand, this::expand);
            root.addOnAttachStateChangeListener(
                    new View.OnAttachStateChangeListener() {
                        public void onViewAttachedToWindow(View v) {
                            if (!disposed && a.foreground) resume();
                        }

                        public void onViewDetachedFromWindow(View v) {
                            a.ui.post(
                                    () -> {
                                        if (!disposed && !visible()) {
                                            pause();
                                            owner.trim();
                                        }
                                    });
                        }
                    });
        }

        void mount(LinearLayout parent) {
            if (root.getParent() instanceof ViewGroup p) p.removeView(root);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.topMargin = a.theme.dp(2);
            parent.addView(root, lp);
            a.theme.paint(root);
            if (!root.bounded) {
                root.setBackground(a.theme.shape(android.graphics.Color.TRANSPARENT, 16, true));
                root.setPadding(a.theme.dp(14), a.theme.dp(12), a.theme.dp(14), a.theme.dp(12));
                root.setClipToOutline(true);
            }
            play.setBackground(a.theme.pill(a.theme.primarySoft, a.theme.primary));
            play.setTextColor(a.theme.primary);
            play.setTypeface(a.theme.face, android.graphics.Typeface.BOLD);
            play.setPadding(a.theme.dp(14), a.theme.dp(7), a.theme.dp(14), a.theme.dp(7));
            if (play.getLayoutParams() instanceof LinearLayout.LayoutParams plp) {
                plp.topMargin = a.theme.dp(8);
                play.setLayoutParams(plp);
            }
            if (expanded != null) a.theme.paint(body);
            theme();
        }

        void expand() {
            if (disposed || expanded != null || !root.bounded) return;
            Page page = expanded = new Page(a, root.naturalHeight ? "시각화 카드" : name, Page.Size.PREVIEW);
            inline.removeView(body);
            page.body.addView(body);
            inline.removeView(status);
            page.body.addView(status);
            inline.removeView(play);
            page.body.addView(play);
            if (root.naturalHeight) theme();
            page.dialog.setOnDismissListener(
                    d -> {
                        a.dialogs.remove(page.dialog);
                        page.body.removeView(body);
                        page.body.removeView(status);
                        page.body.removeView(play);
                        expanded = null;
                        if (!disposed) {
                            inline.addView(body);
                            inline.addView(status);
                            inline.addView(play);
                            if (root.naturalHeight) theme();
                            if (!visible()) pause();
                        }
                    });
        }

        boolean visible() {
            return !disposed && (root.isAttachedToWindow() || expanded != null && expanded.open());
        }

        void preparing(String label) {
            status(label);
            CardGlow.show(status, a.theme);
        }

        void status(String text) {
            CardGlow.clear(status);
            status.setTextColor(a.theme.textMuted);
            if (!text.contentEquals(status.getText())) status.setText(text);
            status.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
        }

        void button(String label, Runnable action) {
            play.setText(label);
            play.setVisibility(View.VISIBLE);
            play.setOnClickListener(v -> action.run());
        }

        void theme() {}

        void resume() {}

        void pause() {}

        void dispose() {
            disposed = true;
            pause();
            if (expanded != null) expanded.close();
        }
    }
}
