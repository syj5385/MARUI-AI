package kr.marui.chat;

import android.graphics.Typeface;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.StyleSpan;
import android.view.*;
import android.view.inputmethod.BaseInputConnection;
import android.widget.*;

import java.util.Locale;

/** Local composer actions. Each pane owns its list, keyboard selection and dialogs. */
final class ChatCommands {
    private enum Command {
        STATUS("/status", R.string.command_status),
        MOBILE("/mobile", R.string.command_mobile),
        USAGE("/usage", R.string.model_usage);

        final String name;
        final int label;

        Command(String name, int label) {
            this.name = name;
            this.label = label;
        }
    }

    private final Chat chat;
    private final ScrollView menu;
    private final LinearLayout items;
    private int selected;

    ChatCommands(Chat chat) {
        this.chat = chat;
        menu = chat.view.findViewById(R.id.chatCommands);
        items = menu.findViewById(R.id.dropdownItems);
        menu.setClipToOutline(true);
        menu.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        chat.prompt.setOnFocusChangeListener((v, focused) -> suggest());
        chat.prompt.setOnKeyListener((v, code, event) -> key(code, event));
    }

    private Command match() {
        String text = chat.draft.text.trim();
        if (!text.startsWith("/")) return null;
        String prefix = text.toLowerCase(Locale.ROOT);
        for (Command command : Command.values())
            if (command.name.startsWith(prefix)) return command;
        return null;
    }

    boolean matches() {
        return match() != null;
    }

    boolean dismiss() {
        if (menu.getVisibility() != View.VISIBLE) return false;
        menu.setVisibility(View.GONE);
        return true;
    }

    void suggest() {
        dismiss();
        if (!chat.prompt.hasFocus()
                || !chat.prompt.isEnabled()
                || chat.prompt.getVisibility() != View.VISIBLE
                || !matches()) return;
        String prefix = chat.draft.text.trim().toLowerCase(Locale.ROOT);
        items.removeAllViews();
        for (Command command : Command.values()) {
            if (!command.name.startsWith(prefix)
                    || command == Command.MOBILE && (chat.sid().isEmpty() || chat.isInstant() || chat.isService() || !chat.current.isNull("shared"))
                    || command == Command.USAGE && !chat.a.usageAllowed) continue;
            TextView row =
                    (TextView)
                            chat.a
                                    .getLayoutInflater()
                                    .inflate(R.layout.item_model_option, items, false);
            SpannableString text =
                    new SpannableString(command.name + "     " + chat.a.getString(command.label));
            text.setSpan(
                    new StyleSpan(Typeface.BOLD),
                    0,
                    command.name.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            row.setText(text);
            row.setTag(command);
            row.setOnClickListener(
                    v -> {
                        selected = items.indexOfChild(v);
                        chat.submit(true, null, null);
                    });
            items.addView(row);
        }
        if (items.getChildCount() == 0) return;
        selected = 0;
        menu.scrollTo(0, 0);
        menu.setVisibility(View.VISIBLE);
        restyle();
    }

    void restyle() {
        Appearance theme = chat.a.theme;
        menu.setBackground(theme.shape(theme.surface, 12, true));
        for (int i = 0; i < items.getChildCount(); i++) {
            TextView row = (TextView) items.getChildAt(i);
            theme.paint(row);
            row.setSelected(i == selected);
            row.setBackground(i == selected ? theme.shape(theme.soft, 8, false) : null);
            row.setTextColor(i == selected ? theme.approvalAction : theme.text);
        }
    }

    private boolean key(int code, KeyEvent event) {
        if (menu.getVisibility() != View.VISIBLE
                || event.getAction() != KeyEvent.ACTION_DOWN
                || !event.hasNoModifiers()
                || BaseInputConnection.getComposingSpanStart(chat.prompt.getText()) >= 0)
            return false;
        switch (code) {
            case KeyEvent.KEYCODE_ESCAPE -> dismiss();
            case KeyEvent.KEYCODE_TAB -> {
                Command command = (Command) items.getChildAt(selected).getTag();
                chat.prompt.setText(command.name);
                chat.prompt.setSelection(chat.prompt.length());
                dismiss();
            }
            case KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN -> {
                int count = items.getChildCount();
                selected = (selected + count + (code == KeyEvent.KEYCODE_DPAD_UP ? -1 : 1)) % count;
                restyle();
                View row = items.getChildAt(selected);
                menu.scrollTo(0, row.getTop());
            }
            default -> {
                return false;
            }
        }
        return true;
    }

    boolean execute() {
        Command command = match();
        if (command == null) return false;
        if (menu.getVisibility() == View.VISIBLE)
            command = (Command) items.getChildAt(selected).getTag();
        if (command == Command.USAGE && !chat.a.usageAllowed) {
            chat.a.notice("현재 키로 모델 사용량을 조회할 수 없습니다.");
            return true;
        }
        chat.prompt.setText("");
        chat.a.keyboard(false);
        switch (command) {
            case STATUS -> new Sessions(chat).details();
            case MOBILE -> new MobileChat(chat).show();
            case USAGE -> new ModelUsage(chat.a).show();
        }
        return true;
    }
}
