package kr.marui.chat;

import static kr.marui.chat.Json.*;
import java.time.*;
import java.util.*;
import org.json.JSONObject;

/** Device-only views of encrypted schedules and inbox entries. Never posted as Gateway turns. */
final class DeviceTimeline {
    static final class Result extends JSONObject {
        final long ready;
        final String title;
        final boolean failed;

        Result(long seq,long ready,String title,boolean failed,String answer) {
            this.ready=ready;
            this.title=title;
            this.failed=failed;
            String time=Instant.ofEpochSecond(ready).toString();
            set(this,"turn_id","local:"+seq);
            set(this,"created_at",time);
            set(this,"completed_at",time);
            set(this,"status","completed");
            set(this,"message",obj("content",answer));
        }
    }

    record Snapshot(long version,List<JSONObject> jobs,List<Result> runs) {}

    private final Transcript transcript;
    private final Map<String,JSONObject> cards=new HashMap<>();
    private long version=-1;
    private int request;
    boolean linksChecked;

    DeviceTimeline(Transcript transcript) {this.transcript=transcript;}

    void clear() {
        cards.clear();
        linksChecked=false;
        version=-1;
        request++;
    }

    boolean eligible() {
        Chat c=transcript.c;
        return !c.sid().isEmpty() && !c.isInstant() && !c.isService() && c.current.isNull("shared")
                && !c.a.mobileScope.isEmpty();
    }

    void refresh() {
        Chat c=transcript.c;
        if(!eligible() || !MobileStore.exists(c.a,c.a.mobileScope))return;
        String sid=c.sid(), scope=c.a.mobileScope;
        int ticket=++request;
        long previous=version;
        c.a.run(()->MobileStore.open(c.a).timeline(scope,sid,previous),snapshot->{
            if(snapshot!=null && request==ticket && scope.equals(c.a.mobileScope) && sid.equals(c.sid()) && eligible())
                apply(snapshot);
        },error->{ /* Keep chat available while the encrypted store is unavailable. */ });
    }

    JSONObject card(String turn) {
        return eligible()?cards.get(turn):null;
    }

    void apply(Snapshot snapshot) {
        if(!eligible() || snapshot.version()<=version)return;
        version=snapshot.version();
        Map<String,JSONObject> next=new HashMap<>();
        for(JSONObject job:snapshot.jobs()) {
            String turn=str(job,"originTurn");
            if(!turn.isEmpty() && transcript.c.sid().equals(str(job,"session")))next.put(turn,job);
        }
        Set<String> affected=new HashSet<>(cards.keySet());
        affected.addAll(next.keySet());
        for(String turn:affected) {
            if(Objects.equals(String.valueOf(cards.get(turn)),String.valueOf(next.get(turn))))continue;
            if(next.containsKey(turn))cards.put(turn,next.get(turn)); else cards.remove(turn);
            int index=transcript.find(turn);
            if(index>=0)transcript.notifyItemChanged(index);
        }

        // Inbox sequence numbers are stable across refreshes, reopening and individual deletions.
        List<JSONObject> items=transcript.items;
        Set<String> missing=new HashSet<>();
        for(Result run:snapshot.runs())missing.add(str(run,"turn_id"));
        for(int i=items.size()-1;i>=0;i--) {
            JSONObject row=items.get(i);
            if(row instanceof Result && !missing.remove(str(row,"turn_id"))) {
                items.remove(i);
                transcript.notifyItemRemoved(i);
            }
        }
        int index=0;
        for(Result run:snapshot.runs()) {
            if(!missing.contains(str(run,"turn_id")))continue;
            while(index<items.size() && timestamp(items.get(index))<=run.ready)index++;
            items.add(index,run);
            transcript.notifyItemInserted(index++);
        }
        transcript.c.controls();
    }

    private static long timestamp(JSONObject item) {
        if(item instanceof Result local)return local.ready;
        try {return Instant.parse(str(item,"created_at",str(item,"completed_at"))).getEpochSecond();}
        catch(DateTimeException missing){return 0;}
    }
}
