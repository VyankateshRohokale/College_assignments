import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;

public class CRUD_PreparedStatement {

    /**
     * Creates the table. Uses Statement as DDL doesn't benefit from PreparedStatement.
     * Added DROP TABLE IF EXISTS to make the script re-runnable.
     */
    static void create_table(Connection con) throws SQLException {
        // Use a standard Statement for DDL (Data Definition Language)
        try (Statement st = con.createStatement()) {
            String sqlDrop = "DROP TABLE IF EXISTS COMPANY";
            st.executeUpdate(sqlDrop);
            System.out.println("Dropped existing table (if any).");

            String sqlCreate = "CREATE TABLE COMPANY (ID INT PRIMARY KEY NOT NULL,NAME VARCHAR(10) NOT NULL,AGE INT NOT NULL, ADDRESS VARCHAR(50), SALARY INT)";
            st.executeUpdate(sqlCreate);
            System.out.println("Table Created Successfully");
        }
    }

    /**
     * Inserts data using PreparedStatement.
     */
    static void insert_table(Connection con) throws SQLException {
        String sql = "INSERT INTO COMPANY (ID,NAME,AGE,ADDRESS,SALARY) VALUES (?, ?, ?, ?, ?)";
        
        try (PreparedStatement ps = con.prepareStatement(sql)) {
            // Record 1
            ps.setInt(1, 1);
            ps.setString(2, "Paul");
            ps.setInt(3, 32);
            ps.setString(4, "California");
            ps.setInt(5, 20000); // Use setInt to match table DDL
            ps.executeUpdate();

            // Record 2
            ps.setInt(1, 2);
            ps.setString(2, "Allen");
            ps.setInt(3, 25);
            ps.setString(4, "Texas");
            ps.setInt(5, 15000); // Use setInt to match table DDL
            ps.executeUpdate();
            
            System.out.println("Records inserted successfully.");
        }
    }

    /**
     * Reads data using PreparedStatement.
     */
    static void read_table(Connection con) throws SQLException {
        String sql = "SELECT * FROM COMPANY;";
        
        // Use try-with-resources for both PreparedStatement and ResultSet
        try (PreparedStatement ps = con.prepareStatement(sql);
             ResultSet rs = ps.executeQuery()) {
            
            while (rs.next()) {
                System.out.println("ID = " + rs.getInt("id"));
                System.out.println("NAME = " + rs.getString("name"));
                System.out.println("AGE = " + rs.getInt("age"));
                System.out.println("ADDRESS = " + rs.getString("address"));
                System.out.println("SALARY = " + rs.getInt("salary")); // Use getInt
                System.out.println();
            }
        }
    }

    /**
     * Updates data using PreparedStatement.
     */
    static void update_table(Connection con) throws SQLException {
        String sql = "UPDATE COMPANY set SALARY = ? where ID = ?";
        
        try (PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, 25000); // 1st parameter: SALARY
            ps.setInt(2, 1);     // 2nd parameter: ID
            
            int rowsAffected = ps.executeUpdate();
            System.out.println("Record updated. Rows affected: " + rowsAffected);
        }
    }

    /**
     * Deletes data using PreparedStatement.
     */
    static void delete_table(Connection con) throws SQLException {
        String sql = "DELETE from COMPANY where ID = ?";
        
        try (PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, 2); // 1st parameter: ID
            
            int rowsAffected = ps.executeUpdate();
            System.out.println("Record deleted. Rows affected: " + rowsAffected);
        }
    }

    public static void main(String[] args) {
        // Connection details
        String db = "jdbc:mysql://localhost:3306/student";
        String user = "root";
        String password = "admin@123";

        try {
            // Load the driver (optional for modern JDBC, but good practice)
            Class.forName("com.mysql.cj.jdbc.Driver");

            // Use try-with-resources to ensure the connection is always closed
            try (Connection con = DriverManager.getConnection(db, user, password)) {
                if (con != null) {
                    System.out.println("Connection established successfully!\n");
                    
                    CRUD_PreparedStatement.create_table(con);

                    System.out.println("\n--- Inserting Records ---");
                    CRUD_PreparedStatement.insert_table(con);

                    System.out.println("\n--- Reading After Insert ---");
                    CRUD_PreparedStatement.read_table(con);

                    System.out.println("\n--- Updating Record (ID=1) ---");
                    CRUD_PreparedStatement.update_table(con);

                    System.out.println("\n--- Reading After Update ---");
                    CRUD_PreparedStatement.read_table(con);

                    System.out.println("\n--- Deleting Record (ID=2) ---");
                    CRUD_PreparedStatement.delete_table(con);

                    System.out.println("\n--- Reading After Delete ---");
                    CRUD_PreparedStatement.read_table(con);

                } else {
                    System.out.println("Connection not established");
                }
            }
        } catch (SQLException e) {
            System.err.println("Database Error:");
            e.printStackTrace();
        } catch (ClassNotFoundException e) {
            System.err.println("JDBC Driver not found:");
            e.printStackTrace();
        }
    }
}