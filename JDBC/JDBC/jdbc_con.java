import java.sql.Connection;
import java.lang.Thread;
import java.sql.DriverManager;
import java.sql.SQLException;

class Counter extends Thread
{
    private String name;
    Counter(String name)
    {
        this.name = name;
    }


    public synchronized void run()
    {
        for(int i = 1; i<=5; i++)
        {

            
            
            System.out.println(name + "Prints" + i);
                
           
            

        }






    }



}





class product 
{

    int product_id;

    String product_name;

    float product_price;

    product(int id, String name, float price) 
    {

        product_id = id;

        product_name = name;

        product_price = price;

        display();

    }


    void display() 
    {

        System.out.println("product id: "+ product_id);

        System.out.println("product name : "+ product_name);

        System.out.println("product price : "+ product_price);


    }

}







public class jdbc_con 
{

    public static void main(String[] args) 
    {


    product p1 = new product(101, "laptop", 55000);

           product p2 = new product(102, "PC", 20000);

        product p3 = new product(103, "phone", 1500);

           product p4 = new product(104, "headp", 500);



        Counter t1 = new Counter("t1");
        Counter t2 = new Counter("t2");
        Counter t3 = new Counter("t3");
        t1.start();
        t2.start();
        t3.start();




        String db = "jdbc:mysql://localhost:3306/employee";

        String user = "root";
        String password = "admin@123";

        try {
            Class.forName("com.mysql.cj.jdbc.Driver");

            try (Connection con = DriverManager.getConnection(db, user, password)) 
            {
                System.out.println("Connection successful!");
            }

        } 
        catch (ClassNotFoundException e) 
        {
            System.out.println("MySQL JDBC Driver not found!");
            e.printStackTrace();

        } 
        catch (SQLException e) 
        {
            System.out.println("Database connection failed!");
            e.printStackTrace();
        }










    }
}