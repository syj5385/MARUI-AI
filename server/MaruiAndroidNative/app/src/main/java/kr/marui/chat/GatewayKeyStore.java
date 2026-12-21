package kr.marui.chat;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class GatewayKeyStore {
    private static final String PROVIDER = "AndroidKeyStore";
    private static final String ALIAS = "marui.gateway.v1";
    private static final String ENTRY = "gateway_key";
    private static final String TRANSFORMATION = "AES/GCM/NoPadding";
    private final SharedPreferences preferences;

    GatewayKeyStore(Context context) {
        preferences = context.getSharedPreferences("marui_credentials", Context.MODE_PRIVATE);
    }

    boolean hasKey() {
        return preferences.contains(ENTRY);
    }

    synchronized String read() throws GeneralSecurityException, IOException {
        String stored = preferences.getString(ENTRY, null);
        if (stored == null) return null;
        String[] fields = stored.split(":", -1);
        if (fields.length != 2) throw new GeneralSecurityException("Invalid encrypted credential");
        try {
            Cipher cipher = Cipher.getInstance(TRANSFORMATION);
            cipher.init(
                    Cipher.DECRYPT_MODE,
                    key(false),
                    new GCMParameterSpec(128, Base64.decode(fields[0], Base64.NO_WRAP)));
            return new String(
                    cipher.doFinal(Base64.decode(fields[1], Base64.NO_WRAP)),
                    StandardCharsets.UTF_8);
        } catch (IllegalArgumentException e) {
            throw new GeneralSecurityException("Invalid encrypted credential", e);
        }
    }

    synchronized void save(String value) throws GeneralSecurityException, IOException {
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.ENCRYPT_MODE, key(true));
        byte[] ciphertext = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
        String record =
                Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP)
                        + ":"
                        + Base64.encodeToString(ciphertext, Base64.NO_WRAP);
        if (!preferences.edit().putString(ENTRY, record).commit())
            throw new IOException("Could not save credential");
    }

    synchronized void clear() {
        preferences.edit().remove(ENTRY).apply();
    }

    private SecretKey key(boolean create) throws GeneralSecurityException, IOException {
        KeyStore keyStore = KeyStore.getInstance(PROVIDER);
        keyStore.load(null);
        if (keyStore.getKey(ALIAS, null) instanceof SecretKey existing) return existing;
        if (!create) throw new GeneralSecurityException("Stored key is unavailable");
        KeyGenerator generator =
                KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, PROVIDER);
        generator.init(
                new KeyGenParameterSpec.Builder(
                                ALIAS,
                                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                        .setKeySize(256)
                        .build());
        return generator.generateKey();
    }
}
