import java.sql.CallableStatement;
import java.sql.Connection;
import java.sql.DriverManager;
import java.util.Scanner;

public class callable_statement {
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
            int success=0;
            CallableStatement stmt = con.prepareCall("call add_student(?,?,?)");
			stmt.setInt(1, rollno);
			stmt.setString(2, name);
            stmt.registerOutParameter(3, java.sql.Types.INTEGER);
            stmt.executeUpdate();
            success = stmt.getInt(3);
            System.out.println(success+" row inserted");
            stmt.close();
            con.close();
            sc.close();
        } else {
            System.out.println("Connection not established");
        }
    }
}
