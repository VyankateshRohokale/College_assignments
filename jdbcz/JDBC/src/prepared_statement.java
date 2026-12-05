import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.util.Scanner;

public class prepared_statement {
    public static void main(String[] args) throws Exception {
        Class.forName("com.mysql.cj.jdbc.Driver");
        String db = "jdbc:mysql://localhost:3306/jdbc_demo";
        String user = "root";
        String password = "admin";
        Connection con = DriverManager.getConnection(db, user, password);
        if (con != null) {
            Scanner sc = new Scanner(System.in);
            System.out.print("Enter roll no: ");
            int rollno = sc.nextInt();
            System.out.print("Enter Name: ");
            String name = sc.next();
            String query = "insert into student values(?,?)";
            PreparedStatement myStmt = con.prepareStatement(query);
            myStmt.setInt(1, rollno);
            myStmt.setString(2, name);
            myStmt.execute();
            System.out.println("1 row inserted");
            myStmt.close();
            con.close();
            sc.close();
        } else {
            System.out.println("Connection not established");
        }
    }
}
