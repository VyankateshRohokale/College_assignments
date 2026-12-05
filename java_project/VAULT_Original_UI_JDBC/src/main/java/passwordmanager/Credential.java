package passwordmanager;

public class Credential {

    private final long id;
    private final String website;
    private final String username;
    private final String password;

    public Credential(long id, String website, String username, String password) {
        this.id = id;
        this.website = website;
        this.username = username;
        this.password = password;
    }

    public long getId() {
        return id;
    }

    public String getWebsite() {
        return website;
    }

    public String getUsername() {
        return username;
    }

    public String getPassword() {
        return password;
    }
}