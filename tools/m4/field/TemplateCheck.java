import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** Query only count, revision and opaque ID. No nickname, ciphertext or key access. */
public final class TemplateCheck {
    public static void main(String[] args) throws Exception {
        SQLiteDatabase db = SQLiteDatabase.openDatabase(
            "/data/user/0/com.faceoslab/databases/identities.db", null,
            SQLiteDatabase.OPEN_READONLY | SQLiteDatabase.NO_LOCALIZED_COLLATORS);
        try (Cursor row = db.rawQuery("SELECT (SELECT version FROM revision WHERE id=1), " +
                "count(*), min(id) FROM identities", null)) {
            if (!row.moveToFirst() || row.isNull(0) || row.getInt(1) != 1) {
                throw new IllegalStateException("missing revision or not a single template");
            }
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(
                    row.getString(2).getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder();
            for (byte b : digest) hex.append(String.format(java.util.Locale.ROOT, "%02x", b));
            System.out.println(row.getInt(0) + " " + row.getInt(1) + " " + hex);
        } finally {
            db.close();
        }
    }
}
