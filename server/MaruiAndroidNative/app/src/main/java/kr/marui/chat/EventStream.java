package kr.marui.chat;

import java.io.*;

final class EventStream {
    interface Sink {
        boolean event(long id, String type, String data) throws Exception;
    }

    // Consume a whole event before advancing the resume cursor.
    static long read(BufferedReader input, long cursor, Sink sink) throws Exception {
        String type = "", line;
        long id = 0;
        StringBuilder data = new StringBuilder();
        while ((line = input.readLine()) != null) {
            if (line.isEmpty()) {
                // Live snapshots are not replay events. They have no id and must never
                // consume the next numbered delta, approval or completion.
                if (data.length() > 0
                        && id == 0
                        && (type.equals("mobile.call") || type.equals("work.jobs") || type.equals("work.reports") || type.equals("work.history"))) {
                    if (!sink.event(0, type, data.toString())) break;
                } else if (data.length() > 0 && id > cursor) {
                    cursor = id;
                    if (!sink.event(id, type, data.toString())) break;
                }
                type = "";
                id = 0;
                data.setLength(0);
            } else if (line.startsWith("id:")) id = Long.parseLong(line.substring(3).trim());
            else if (line.startsWith("event:")) type = line.substring(6).trim();
            else if (line.startsWith("data:")) {
                if (data.length() > 0) data.append('\n');
                data.append(line.substring(line.startsWith("data: ") ? 6 : 5));
            }
        }
        return cursor;
    }
}
