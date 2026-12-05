
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.Scanner;
public class ConnectDb {

    public static void main(String[] args)
            throws ClassNotFoundException, SQLException {

        Class.forName("com.mysql.cj.jdbc.Driver");

        Connection con = DriverManager.getConnection("jdbc:mysql://localhost:3306/employee","root","admin@123");

        System.out.println("Database connected successfully!");

        System.out.println("Enter the Day number : ");

            Scanner sc = new Scanner(System.in);

            int day = sc.nextInt();

            switch(day)
            {
                case 1:
                    System.out.println("Monday");
                    break;
                case 2 :
                    System.out.println("Tuesday");
                    break;

                case 3:
                    System.out.println("Wednesday");
                    break;

                default :
                    System.out.println("Invalid Input...");

                sc.close();
                System.out.println("Thank you..");

            }








        con.close();
    }
}