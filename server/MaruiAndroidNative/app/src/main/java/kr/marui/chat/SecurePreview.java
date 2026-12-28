package kr.marui.chat;

import static android.view.WindowManager.LayoutParams.FLAG_SECURE;
import static kr.marui.chat.Json.*;

import android.view.*;
import android.widget.*;
import org.json.JSONObject;

/** Only the authenticated controls response can enable the inline editor. */
final class SecurePreview extends Previews.Card {
    final Page form;
    final Cards cards;
    private boolean loaded, editing;

    SecurePreview(Previews owner, JSONObject file) {
        super(owner, file);
        cards = new Cards(owner.chat);
        form = new Page(this);
        root.findViewById(R.id.previewExpand).setVisibility(View.GONE);
        root.findViewById(R.id.previewTitle).setVisibility(View.GONE);
        root.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        status("");
        theme();
    }

    @Override void theme() {
        int pad = a.theme.dp(16);
        root.setPadding(pad, pad, pad, pad);
        root.setBackground(a.theme.shape(android.graphics.Color.TRANSPARENT, 16, true));
        root.setClipToOutline(true);
    }

    @Override void resume() {
        if (loaded || disposed) return;
        loaded = true;
        cards.load(form, path);
    }

    // A growing last row normally follows the bottom of the conversation.
    // Keep the beginning of the form in sight instead of jumping to Submit.
    void anchor() {
        Chat chat = owner.chat;
        View row = chat.list.findContainingItemView(root);
        if (row == null) return;
        int position = chat.list.getChildAdapterPosition(row);
        if (position < 0) return;
        android.graphics.Rect rect = new android.graphics.Rect();
        root.getDrawingRect(rect);
        ((ViewGroup) row).offsetDescendantRectToMyCoords(root, rect);
        View header = row.findViewById(R.id.intentHeader);
        int inset = header != null && header.getVisibility() == View.VISIBLE ? header.getHeight() : 0;
        chat.history.keepPosition(position, inset - rect.top);
    }

    // The activity window can have editors in both panes at the same time.
    void protect(boolean enabled) {
        if (editing == enabled) return;
        editing = enabled;
        Window window = a.getWindow();
        if (enabled) {
            if (a.secureEditors++ == 0) {
                a.alreadySecure = (window.getAttributes().flags & FLAG_SECURE) != 0;
                window.addFlags(FLAG_SECURE);
            }
        } else if (--a.secureEditors == 0 && !a.alreadySecure) {
            window.clearFlags(FLAG_SECURE);
        }
    }

    @Override void pause() {
        if (!editing || (visible() && !disposed)) return;
        for (int i = 0; i < body.getChildCount(); i++)
            if (body.getChildAt(i) instanceof EditText field) field.setText("");
        if (!form.saving) {
            form.clear();
            loaded = false;
        }
        protect(false);
    }
}
