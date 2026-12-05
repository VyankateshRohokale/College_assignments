# VAULT Password Manager

This version keeps the submitted Swing/FlatLaf UI and changes credential storage to SQLite JDBC. Account registration/login remains in the existing AccountManager, while credential CRUD is handled by JDBC. Usernames and passwords are encrypted together using AES-GCM; website/service names remain plaintext so the table can search them. The SQLite file is stored at `~/.password-manager/vault.db`.

## Requirements
- JDK 17 or newer
- Maven 3.8+

## Run
```bash
mvn clean compile
mvn exec:java
```

## Evaluation mapping
- Inheritance: `EditableTableModel extends DefaultTableModel`
- Collections: `ArrayList` and `List` in the UI and store
- Exception handling: validation, `try/catch/finally`, propagated exceptions
- JDBC CRUD: SQLite `INSERT`, `SELECT`, `UPDATE`, `DELETE` in `CredentialStore`
- GUI: submitted Java Swing/FlatLaf interface
- Multithreading: `SwingWorker` for add, edit and delete database operations

Note: credentials in the previous `.vault` file format are not automatically migrated into SQLite. Keep a backup of `~/.password-manager` before testing this version. This is a student project, not a professionally audited password manager.
