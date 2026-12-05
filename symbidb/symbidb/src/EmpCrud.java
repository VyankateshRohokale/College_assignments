import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.Scanner;

public class EmpCrud {

    public static void main(String[] args) throws SQLException {

        Scanner sc = new Scanner(System.in);

        Connection con = DBConnection.getConnection();

        System.out.println("==== Employee Menu ====");
        System.out.println("1 : Insert");
        System.out.println("2 : Display");
        System.out.println("3 : Update");
        System.out.println("4 : Delete");
        System.out.println("5 : Exit");

        while (true) {

            System.out.println("Enter Choice : ");
            int choice = sc.nextInt();

            switch (choice) {

                case 1:
                   System.out.println("Enter id : ");
                  int id = sc.nextInt();

                  sc.nextLine();

                         System.out.print("Enter name : ");
                     String name = sc.nextLine();

                          System.out.println("Enter the Salary : ");
                          int sal = sc.nextInt();

                                  String sql = "INSERT INTO employee (e_id, e_name, e_sal) VALUES (?, ?, ?)";

                             PreparedStatement ps = con.prepareStatement(sql);

                             ps.setInt(1, id);
                             ps.setString(2, name);
                             ps.setInt(3, sal);

                                int rows = ps.executeUpdate();

                        if (rows > 0) 
                            {
                       System.out.println("Employee inserted successfully!");
                     }

                         ps.close();
                         break;

                
                
                         case 2:

                             System.out.println("Employee List:");

                 sql = "SELECT * FROM employee";

                           ps = con.prepareStatement(sql);

                           ResultSet rs = ps.executeQuery();

                           System.out.println("ID  Name  Salary");

                           while (rs.next()) {

                               System.out.println(

                                   rs.getInt("e_id") + "  " +

                                   rs.getString("e_name") + "  " +

                                  rs.getInt("e_sal")

                               );

                           }

                           rs.close();

                           ps.close();

                           break;

                case 3:
    System.out.println("Enter Employee ID to update: ");
    int updateId = sc.nextInt();

    sc.nextLine();

    System.out.println("Enter new Name: ");
    String name3 = sc.nextLine();

    System.out.println("Enter updated Salary: ");
    int sal3 = sc.nextInt();

    String sql3 = "UPDATE employee SET e_name=?, e_sal=? WHERE e_id=?";

    PreparedStatement ps3 = con.prepareStatement(sql3);

    ps3.setString(1, name3);
    ps3.setInt(2, sal3);
    ps3.setInt(3, updateId);

    int rows3 = ps3.executeUpdate();

    if (rows3 > 0) {
        System.out.println("Employee updated successfully!");
    } else {
        System.out.println("Employee ID not found!");
    }

    ps3.close();

    break;

                case 4:
                    System.out.println("Want to Delete");
                    System.out.println("Enter e_id : ");
                    int e_id = sc.nextInt();
                    String sql4 = "delete from employee where e_id = ?";

                    PreparedStatement ps4 = con.prepareStatement(sql4);
                    ps4.setInt(1,e_id);
                    int i = ps4.executeUpdate();
                    break;

                case 5:
                    System.out.println("Exited program...");
                    con.close();
                    sc.close();
                    System.exit(0);

                default:
                    System.out.println(
                        "Invalid choice only 1 - 5 is allowed...."
                    );
            }
        }
    }
}