package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.autofill.AutofillValue;
import android.widget.EditText;

/** Some autofill services still consider an editable field marked importantForAutofill="no". */
public final class ChatPrompt extends EditText {
    public ChatPrompt(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override
    public int getAutofillType() {
        return AUTOFILL_TYPE_NONE;
    }

    @Override
    public AutofillValue getAutofillValue() {
        return null;
    }

    @Override
    public void autofill(AutofillValue value) {
        // Never replace a chat draft with credentials, even on an explicit fill request.
    }
}
