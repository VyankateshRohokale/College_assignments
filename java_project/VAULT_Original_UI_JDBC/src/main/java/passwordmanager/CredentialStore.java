package passwordmanager;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.util.ArrayList;
import java.util.List;

public class CredentialStore {

    public static void save(
            String email,
            String website,
            String username,
            String password,
            byte[] key) throws Exception {

        String encryptedPassword = VaultManager.encrypt(password, key);

        String sql = """
            INSERT INTO credentials
            (email, website, username, encrypted_password)
            VALUES (?, ?, ?, ?)
        """;

        try (Connection connection = Database.getConnection();
             PreparedStatement statement = connection.prepareStatement(sql)) {

            statement.setString(1, email);
            statement.setString(2, website);
            statement.setString(3, username);
            statement.setString(4, encryptedPassword);
            statement.executeUpdate();
        }
    }

    public static List<Credential> getAll(
            String email,
            byte[] key) throws Exception {

        List<Credential> credentials = new ArrayList<>();

        String sql = """
            SELECT id, website, username, encrypted_password
            FROM credentials
            WHERE email = ?
            ORDER BY id DESC
        """;

        try (Connection connection = Database.getConnection();
             PreparedStatement statement = connection.prepareStatement(sql)) {

            statement.setString(1, email);

            try (ResultSet result = statement.executeQuery()) {
                while (result.next()) {
                    String password = VaultManager.decrypt(
                            result.getString("encrypted_password"), key);

                    credentials.add(new Credential(
                            result.getLong("id"),
                            result.getString("website"),
                            result.getString("username"),
                            password
                    ));
                }
            }
        }

        return credentials;
    }

    public static void update(
            String email,
            long id,
            String website,
            String username,
            String password,
            byte[] key) throws Exception {

        String encryptedPassword = VaultManager.encrypt(password, key);

        String sql = """
            UPDATE credentials
            SET website = ?, username = ?, encrypted_password = ?
            WHERE id = ? AND email = ?
        """;

        try (Connection connection = Database.getConnection();
             PreparedStatement statement = connection.prepareStatement(sql)) {

            statement.setString(1, website);
            statement.setString(2, username);
            statement.setString(3, encryptedPassword);
            statement.setLong(4, id);
            statement.setString(5, email);

            if (statement.executeUpdate() == 0) {
                throw new Exception("Credential not found.");
            }
        }
    }

    public static void delete(String email, long id) throws Exception {
        String sql = """
            DELETE FROM credentials
            WHERE id = ? AND email = ?
        """;

        try (Connection connection = Database.getConnection();
             PreparedStatement statement = connection.prepareStatement(sql)) {

            statement.setLong(1, id);
            statement.setString(2, email);

            if (statement.executeUpdate() == 0) {
                throw new Exception("Credential not found.");
            }
        }
    }
}