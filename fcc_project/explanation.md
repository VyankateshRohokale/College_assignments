# VAULT 2.0 — How It Works (Presentation Guide)

This document explains the whole project in simple terms: what it does, how every flow works step by step, which file does what, and how to answer the questions you are likely to be asked.

---

## 1. The one-minute pitch

> **VAULT is a password manager that runs in the browser.** You save your website logins in it, protected by one master password.
>
> The special part: **your passwords are encrypted inside your own browser before they are sent to the server.** The server and database only ever store scrambled data (ciphertext). Even we, the people running the server, cannot read your saved passwords. The server never even receives your master password.
>
> It is built with **HTML/CSS/JavaScript** on the frontend, **Java Spring Boot** on the backend and **PostgreSQL** as the database.

It is version 2.0 of my earlier **Java Swing desktop app** (VAULT 1.0), rebuilt as a full-stack web application.

---

## 2. The big picture

```
┌──────────────────────────────┐        HTTPS         ┌──────────────────────────┐        ┌──────────────┐
│          BROWSER             │  ─────────────────►  │   SPRING BOOT SERVER     │  ───►  │  POSTGRESQL  │
│                              │                      │                          │        │              │
│  • Pages (HTML/CSS/JS)       │  sends: login key +  │  • Checks who you are    │        │  • users     │
│  • crypto.js does ALL        │  encrypted data only │  • Checks you own the    │        │  • credentials│
│    encryption & decryption   │                      │    data you ask for      │        │              │
│  • Vault key kept in memory  │  ◄─────────────────  │  • Stores ciphertext     │  ◄───  │  only hashes │
│                              │  receives: encrypted │  • NEVER decrypts        │        │  + ciphertext│
└──────────────────────────────┘  data only           └──────────────────────────┘        └──────────────┘
      TRUSTED (your device)                              Only sees scrambled data
```

**Key idea:** the browser is the only place where your real passwords exist in readable form.

---

## 3. Technologies used, and why

| Part | Technology | Why |
|---|---|---|
| Frontend | HTML5, CSS3, vanilla JavaScript | Requirement: no frameworks. Simple and fast. |
| Encryption in browser | **Web Crypto API** (built into every modern browser) | Secure, fast, no external library needed |
| Backend | **Java 17 + Spring Boot 3.5** | Industry-standard Java web framework |
| Security | **Spring Security** | Login sessions, CSRF protection, security headers |
| Database access | **Spring Data JPA / Hibernate** | No handwritten SQL in Java, all queries are parameterized (safe from SQL injection) |
| Database | **PostgreSQL** | Reliable relational database |
| DB migrations | **Flyway** | Creates the tables automatically from `V1__initial_schema.sql` |
| Password hashing | **Argon2id** | Current best-practice password hashing algorithm |
| Testing | JUnit 5, MockMvc, Node test runner | 47 Java tests + 22 JavaScript tests |
| Hosting | Docker + Render | Free HTTPS hosting |

---

## 4. Important concepts (explained simply)

You will be asked about these. Learn the one-line answers.

| Concept | Simple explanation |
|---|---|
| **Hashing** | One-way. You can check if a password matches, but you can never get the password back. Used for **login checking**. |
| **Encryption** | Two-way with a key. Scramble with the key, unscramble with the same key. Used for **saved passwords**, because we need to show them again. |
| **Base64** | Not security at all. It only turns bytes into text so they fit in JSON. |
| **Salt** | Random bytes mixed with the password before hashing, so two users with the same password get different results, and pre-computed "rainbow tables" don't work. |
| **PBKDF2** | Runs a hash 600,000 times on purpose, so guessing passwords is very slow for an attacker. |
| **HKDF** | Takes one key and safely splits it into several independent keys. |
| **AES-256-GCM** | The encryption algorithm. "256" is the key size. "GCM" means it also **detects tampering**: if anyone changes even one bit, decryption fails. |
| **IV / nonce** | A random 12-byte value used once per encryption, so encrypting the same password twice gives different ciphertext. |
| **AAD (Associated Data)** | A label like `"password"` attached to each encryption, so a ciphertext cannot be moved into a different field. |
| **Argon2id** | A slow, memory-heavy hashing algorithm used by the server. It makes guessing expensive even with GPUs. |
| **Session** | After login the server gives the browser a cookie (`VAULT_SESSION`) that proves who you are on later requests. |
| **CSRF** | An attack where another website tricks your browser into sending requests to our site. We block it with a secret token (`X-XSRF-TOKEN`) that other sites cannot read. |
| **Zero-knowledge / client-side encryption** | The server stores your data but has no way of reading it. |

---

## 5. The keys: the heart of the project

This is the most important slide in the presentation.

```
           Your MASTER PASSWORD  (typed in browser, never sent anywhere)
                        │
                        ▼
     PBKDF2-SHA256 (600,000 rounds, with your random salt)
                        │
                        ▼
                   MASTER KEY
                 ┌──────┴───────┐
           HKDF "auth"      HKDF "wrap"
                 │               │
                 ▼               ▼
            AUTH KEY         WRAP KEY  (stays in browser)
                 │               │
   sent to server for login      │ unlocks ──►  VAULT KEY (random 256-bit)
   server stores Argon2id(it)    │                    │
                                 │                    ▼
                                 │         encrypts every saved field:
                                 │         name, URL, username, password, notes
```

**Explain it like this:**
1. From the master password the browser makes **two separate keys**: one to **prove who you are** (auth key) and one to **unlock your vault** (wrap key).
2. Only the **auth key** goes to the server. The server hashes it again with Argon2id before storing it.
3. Knowing the auth key does **not** reveal the wrap key. That is the purpose of the HKDF split.
4. The actual data is encrypted with a separate **random vault key**. The vault key is stored on the server *locked* by the wrap key.
5. **Why the extra vault key?** When you change your master password, we only re-lock that one small key. None of your saved passwords need to be re-encrypted.

**What one encrypted value looks like in the database:**
```
v1.fNPh9eQA57vmIo7Y.VkViVtgoysTFQ/EawLGLsVp043gHYYGPZClHMwI2prnw
│   │                 └── ciphertext + 16-byte tamper-detection tag
│   └── random 12-byte IV (different every time)
└── format version
```

---

## 6. All the flows, step by step

### 6.1 Registration (Sign up)

```
User fills email + master password on register.html
        │
        ▼
auth.js checks: valid email? ≥12 chars? strength "Fair" or better? passwords match? checkbox ticked?
        │
        ▼
crypto.js:  salt = 16 random bytes
            master key = PBKDF2(password, salt, 600,000)
            auth key, wrap key = HKDF(master key)
            vault key = 32 random bytes
            protectedVaultKey = AES-GCM(wrap key, vault key)
        │
        ▼
api.js  POST /api/auth/register  { email, authHash, kdfSalt, kdfIterations, protectedVaultKey }
        │                         (no master password, no vault key in plaintext)
        ▼
Server (AuthController → AuthService):
        • validates every field (Bean Validation)
        • normalizes email (trim + lowercase)
        • rejects duplicate email → 409
        • stores Argon2id(authHash), salt, protectedVaultKey in "users" table
        • creates a new login session (cookie)
        │
        ▼
Browser opens the dashboard directly (vault key still in memory) → "Your vault is ready"
```

### 6.2 Login

```
login.html: email + master password
        │
        ▼
1. POST /api/auth/prelogin {email}
   → server returns that user's salt
   → if the email does NOT exist, it returns a fake but consistent salt, so attackers
     can't find out which emails are registered
        │
        ▼
2. Browser derives auth key + wrap key from (password, salt)
        │
        ▼
3. POST /api/auth/login {email, authHash}
   → Spring Security compares it with the stored Argon2id hash
   → wrong? → "Invalid email or master password." (same message for wrong email and wrong password)
   → 10 failures in 15 minutes? → blocked (HTTP 429)
   → correct? → new session cookie + returns protectedVaultKey
        │
        ▼
4. Browser unlocks the vault key with the wrap key → opens the dashboard
```

### 6.3 Loading the vault (dashboard)

```
GET /api/credentials  → server returns ONLY this user's rows, all encrypted
        │
        ▼
dashboard.js decrypts name, URL and username for each item in the browser
(passwords stay encrypted until you click "show" or "copy")
        │
        ▼
Shows the stat cards, recent items and security summary
```

### 6.4 Add a password

```
"Add password" → modal form (name, URL, username, password, notes, favorite)
        │   • optional: password generator button
        │   • strength meter updates live
        ▼
Browser encrypts EACH field separately with the vault key (fresh random IV each time)
        │
        ▼
POST /api/credentials { encryptedName, encryptedUrl, encryptedUsername, encryptedPassword, encryptedNotes, favorite }
        │
        ▼
Server checks: logged in? CSRF token valid? every value looks like real ciphertext (not plaintext)?
→ saves row with user_id = the logged-in user → returns 201 Created
```

### 6.5 View / show / copy a password
- The **eye icon** decrypts that one password in the browser. It hides again automatically after 20 seconds.
- **Copy** puts it on the clipboard. VAULT tries to clear the clipboard after 30 seconds.
- **Open website** only allows `http`/`https` links, so a malicious `javascript:` link cannot run.

### 6.6 Edit
Decrypt → show in the form → re-encrypt everything with **new random IVs** → `PUT /api/credentials/{id}`.
The browser also tells the server whether the password itself changed (`passwordChanged`). That date is used for the "old password" warning.

### 6.7 Delete
Confirmation dialog → `DELETE /api/credentials/{id}` → server deletes only if the row belongs to you.

### 6.8 Favorites
Star icon → `PATCH /api/credentials/{id}/favorite`. No re-encryption is needed because the favorite flag is not secret.

### 6.9 Search, filter, sort
All done **in the browser** on the decrypted data. The server cannot search because it cannot read the data.
- Search covers name, URL and username.
- Filters: All, Favorites, Needs attention, With website.
- Sorts: recently updated, recently added, A–Z, Z–A, oldest password first.
- Layout: grid or table.

### 6.10 Security Overview
| Check | Where it is computed | How |
|---|---|---|
| Weak passwords | **Browser** | Strength heuristic (length, character variety, common passwords, sequences like "1234") |
| Reused passwords | **Browser** | Compares decrypted passwords with each other in memory |
| Old passwords (180+ days) | **Server** | Uses the `password_updated_at` timestamp |
| Breach monitoring | — | **Not implemented**, and the UI honestly shows "Not available" |

Vault health % = credentials with no problems ÷ total credentials.

### 6.11 Change master password (Settings)
```
current password → derive current keys → unlock vault key (proves the current password is right)
new password     → new salt → derive new keys → re-lock the SAME vault key with the new wrap key
POST /api/auth/change-password → server checks the current auth hash, saves the new one,
                                 signs out all other devices
```
Saved passwords are not touched, because the vault key did not change.

### 6.12 Lock, auto-lock, reload, logout
| Event | What happens |
|---|---|
| **Lock vault** button | Vault key deleted from memory; still logged in; enter master password to unlock |
| **15 minutes inactive** | Same as lock, automatically |
| **Page reload** | Vault key is gone (it was only in memory), so the lock screen appears |
| **Logout** | Session destroyed on the server + vault key cleared |
| **Session expires (30 min)** | Next request gets 401 → sent to the login page |

**Why is the key never saved in localStorage?** Anything in localStorage can be stolen by malicious scripts and stays on the disk. Memory-only is safer.

---

## 7. Which file does what

### Frontend (`src/main/resources/static/`)
| File | Job |
|---|---|
| `index.html` | Landing page |
| `register.html`, `login.html` | Sign up / log in pages |
| `dashboard.html` | The app: sidebar, dashboard, passwords, favorites, security, settings, lock screen |
| `css/base.css` | Design system: colours, spacing, buttons, inputs, modals, toasts |
| `css/landing.css`, `auth.css`, `app.css` | Page-specific styles |
| `js/crypto.js` | **All encryption**: key derivation, AES-GCM encrypt/decrypt |
| `js/api.js` | Every call to the server in one place, plus CSRF token handling and error messages |
| `js/auth.js` | Register and login logic |
| `js/dashboard.js` | Everything inside the app (list, search, add, edit, delete, security, settings, lock) |
| `js/password-generator.js` | Secure random password generator |
| `js/strength.js` | Password strength checker |
| `js/ui.js` | Helpers: toasts, dialogs, copy to clipboard, date formatting |

### Backend (`src/main/java/com/vault/`)
| Package | Files | Job |
|---|---|---|
| `controller/` | `AuthController`, `CredentialController`, `SecurityController` | Receive HTTP requests, call services (kept "thin") |
| `service/` | `AuthService`, `CredentialService`, `SessionService`, `SecurityOverviewService` | Business logic + ownership checks |
| `repository/` | `UserRepository`, `CredentialRepository` | Database queries (Spring Data JPA) |
| `model/` | `User`, `Credential` | Database tables as Java classes |
| `dto/` | `RegisterRequest`, `CredentialRequest`, ... | Shapes of JSON in/out + validation rules |
| `security/` | `SecurityConfig`, `LoginAttemptService`, ... | Session, CSRF, headers, login throttling |
| `crypto/` | `CryptoFormats`, `PreloginSaltGenerator` | Ciphertext format checks, fake salts for unknown emails |
| `exception/` | `GlobalExceptionHandler` | Clean error messages, never stack traces |

**Request path inside the server:**
```
Browser → Spring Security filter (session? CSRF?) → Controller → Service → Repository → PostgreSQL
```

---

## 8. Database (2 tables)

```
users                                   credentials
─────────────────────────               ──────────────────────────────
id (UUID, primary key)          1 ──< N  id (UUID, primary key)
email (unique)                          user_id  → users.id (foreign key)
auth_hash  ($argon2id$...)              encrypted_name       (v1....)
kdf_salt                                encrypted_url        (v1....)
kdf_iterations (≥ 600000)               encrypted_username   (v1....)
protected_vault_key (v1....)            encrypted_password   (v1....)
created_at, updated_at                  encrypted_notes      (v1....)
                                        favorite (true/false)
                                        created_at, updated_at, password_updated_at
```
One user has many credentials. Deleting a user deletes their credentials (`ON DELETE CASCADE`).

**Demo tip:** open the database and show that every value starts with `v1.` and is unreadable.

---

## 9. Security features checklist (good for one slide)

- ✅ Encryption happens in the browser (AES-256-GCM)
- ✅ Master password never sent to the server
- ✅ Separate keys for login and encryption (HKDF)
- ✅ Server stores only an Argon2id hash for login
- ✅ Fresh random IV for every encryption; tampering is detected
- ✅ Each user can only access their own data (checked in every database query)
- ✅ Same error for wrong email and wrong password, plus fake salts, so attackers can't discover accounts
- ✅ Login throttling: too many failures → temporarily blocked
- ✅ Secure session cookie (HttpOnly, SameSite=Strict, Secure on HTTPS)
- ✅ CSRF protection on every change, including login
- ✅ Strict Content-Security-Policy: no outside scripts, no inline scripts
- ✅ No plaintext or secrets in logs or error messages
- ✅ Vault locks on reload and after 15 minutes idle
- ✅ Clipboard cleared after 30 seconds (best effort)
- ✅ Input validation on both frontend and backend

---

## 10. Desktop VAULT 1.0 vs Web VAULT 2.0

| | VAULT 1.0 (desktop) | VAULT 2.0 (web) |
|---|---|---|
| UI | Java Swing + FlatLaf | HTML/CSS/JS, responsive |
| Database | SQLite file on your PC | PostgreSQL server |
| Who encrypts | The Java app | The browser |
| Login check | PBKDF2 hash in a properties file | PBKDF2 in browser → Argon2id on server |
| Users | One computer | Any device with a browser |
| Kept from 1.0 | PBKDF2-SHA256 at 600k iterations, AES-256-GCM, 12-byte random IV, separate salts/keys for login and encryption | |

**Why not just put the desktop logic on a server?** If the server did the encryption, it would see every password. On the web the server is a separate machine that could be hacked, so encryption moved into the browser.

---

## 11. Testing

| What | Count | Examples |
|---|---|---|
| Java tests (`mvn test`) | **47** | register, duplicate email, login success/fail, throttling, CSRF, logout, CRUD, **user B cannot see/edit/delete user A's data**, tampered data detected, no plaintext in DB |
| JavaScript tests (`npm test`) | **22** | encrypt/decrypt, random IVs, tampering rejected, generator includes every character type, strength checker |
| Cross-language test | — | Data encrypted by the real browser code is decrypted by separate Java code, which proves both sides agree on the format |
| Browser test | — | Full journey in real Chrome: sign up, add, search, edit, delete, lock, unlock, change password, second user isolation |

---

## 12. Live demo script (about 5 minutes)

1. **Landing page**: point at "Encrypted in your browser" and the browser vs. server illustration.
2. **Sign up**: type a weak password and show the strength meter rejecting it, then use a strong one.
3. **Empty dashboard**: show the empty state.
4. **Add 3 passwords**:
   - one using the **generator**
   - two that share a weak password like `password123`
5. **Dashboard**: stats update, and "Need attention" shows 2.
6. **All Passwords**: search, filter "Needs attention", switch between grid and table, show/hide a password, copy it.
7. **Security Overview**: weak and reused are detected; breach monitoring honestly says "Not available".
8. **Edit one** to a generated password and watch the health score improve.
9. **Show the database**: everything is `v1.xxxx` ciphertext; the login hash starts with `$argon2id$`.
   ```bash
   psql -d vault -c "select email, left(auth_hash,30), left(protected_vault_key,30) from users;"
   psql -d vault -c "select left(encrypted_name,40), left(encrypted_password,40) from credentials;"
   ```
10. **Reload the page**: the vault is locked because the key was only in memory. Unlock it.
11. **Logout**, then log in with a wrong password: generic error message.
12. (Optional) **Register a second user**: they see 0 items.

---

## 13. Likely questions and answers

**Q: If someone hacks your database, what do they get?**
Emails, Argon2id hashes and ciphertext. To read anything they must guess the master password, and every guess costs 600,000 PBKDF2 rounds plus Argon2id. A strong master password makes this practically impossible.

**Q: Can you (the admin) read users' passwords?**
No. The server never has the vault key or the master password.

**Q: What if the user forgets the master password?**
The data cannot be recovered. That is the price of real client-side encryption, and the sign-up page warns about it.

**Q: Why hash on the server if the browser already ran PBKDF2?**
If the database leaks, an attacker could otherwise copy the stored value and send it to log in. Argon2id prevents that and adds extra guessing cost.

**Q: Why PBKDF2 in the browser and not Argon2?**
The browser's built-in Web Crypto API supports PBKDF2 but not Argon2. 600,000 iterations follows current OWASP guidance.

**Q: Why AES-GCM and not AES-CBC?**
GCM gives encryption plus integrity (tamper detection) in one step.

**Q: What stops user A from reading user B's data by changing the ID in the URL?**
Every query is `findByIdAndOwnerId(id, loggedInUserId)`. The user ID comes from the session, never from the request. Someone else's ID returns 404. This is tested.

**Q: What is SQL injection and are you safe?**
SQL injection is when attacker input gets run as SQL code. We use JPA with parameterized queries, so input is never run as SQL.

**Q: What is XSS and are you safe?**
XSS is when attacker text gets run as a script on the page. All user data is inserted with `textContent` (never `innerHTML`), and the Content-Security-Policy blocks inline and outside scripts.

**Q: Why sessions instead of JWT?**
The frontend and backend are on the same site. An HttpOnly session cookie cannot be read by JavaScript (unlike a JWT in localStorage) and can be revoked instantly on logout.

**Q: How does search work if the server can't read data?**
Search happens in the browser after decryption.

**Q: Is it truly zero-knowledge?**
For stored data, yes: the server cannot decrypt it. But the server still sees metadata (email, number of items, dates). If the server were hacked, it could send malicious JavaScript, so we describe it honestly as "client-side encryption". Mitigations are HTTPS, a strict CSP and no third-party scripts.

**Q: What are the limitations?**
No 2FA, no account recovery, no breach checking, no import/export. Sessions are stored in server memory, so a restart logs users out. Master password strength can only be checked in the browser. Clipboard clearing is best effort.

**Q: Future improvements?**
2FA/passkeys, encrypted export/import (including from the desktop app), a browser extension for autofill, privacy-safe breach checking, and Argon2 in the browser via WebAssembly.

---

## 14. How to run it (quick reminder)

```bash
cd ~/Desktop/fcc_project
mvn spring-boot:run          # then open http://localhost:8787
mvn test                     # Java tests
npm test                     # JavaScript tests
```

If the database isn't running: `brew services start postgresql@14`.
