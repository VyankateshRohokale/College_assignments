import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.Statement;
import java.util.Scanner;

public class statement {
    public static void main(String[] args) throws Exception {
        Class.forName("com.mysql.cj.jdbc.Driver");
        String db = "jdbc:mysql://localhost:3306/jdbc_demo";
        String user="root";
        String password="admin";
        Connection con=DriverManager.getConnection(db, user, password);
        if(con!=null){
            Statement st=con.createStatement();
            String query="insert into student values(10,'aditi')";
            st.executeUpdate(query);
            System.out.println("1 row inserted");

            Scanner sc=new Scanner(System.in);
            System.out.print("Enter roll no: ");
            int rollno=sc.nextInt();
            System.out.print("Enter Name: ");
            String name=sc.next();
            query="insert into student values("+rollno+",'"+name+"')";
            st.executeUpdate(query);
            System.out.println("1 row inserted");
            st.close();
            con.close();
            sc.close();
        }
        else{
            System.out.println("Connection not established");
        }
    }
}