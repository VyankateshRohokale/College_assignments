package passwordmanager;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;

public class Database {

    private static final Path DATABASE_DIRECTORY =
        Path.of(System.getProperty("user.home"), ".vault");

    private static final Path DATABASE_PATH =
        DATABASE_DIRECTORY.resolve("vault.db");

    private static final String URL =
        "jdbc:sqlite:" + DATABASE_PATH;

    public static Connection getConnection() throws SQLException {
        try {
            Files.createDirectories(DATABASE_DIRECTORY);
        } catch (Exception e) {
            throw new SQLException(
                "Could not create database directory: "
                    + DATABASE_DIRECTORY,
                e
            );
        }

        return DriverManager.getConnection(URL);
    }

    public static void initialize() throws Exception {
        Files.createDirectories(DATABASE_DIRECTORY);

        try (
            Connection connection = getConnection();
            Statement statement = connection.createStatement()
        ) {
            statement.execute("""
                CREATE TABLE IF NOT EXISTS credentials (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL,
                    website TEXT NOT NULL,
                    username TEXT NOT NULL,
                    encrypted_password TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """);

            statement.execute("""
                CREATE INDEX IF NOT EXISTS idx_credentials_email
                ON credentials(email)
            """);
        }
    }
}