package local.llmgateway.test;

import androidx.annotation.NonNull;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

public final class PushService extends FirebaseMessagingService {
    @Override public void onNewToken(@NonNull String token) {
        if (MessageService.enabled(this)) DeliveryWorker.schedule(this,true);
    }

    @Override public void onDeletedMessages() {
        if (MessageService.enabled(this)) DeliveryWorker.schedule(this,false);
    }

    @Override public void onMessageReceived(@NonNull RemoteMessage message) {
        String id = message.getData().get("installation");
        if (id == null || !Delivery.current(this,id)) return;
        String kind = message.getData().get("kind");
        if ("test".equals(kind))
            Delivery.show(this,id,"test",null,"FCM 테스트 알림을 받았습니다.",true);
        if ("sync".equals(kind)) DeliveryWorker.schedule(this,false);
    }
}
