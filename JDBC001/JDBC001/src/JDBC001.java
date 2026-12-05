
import java.sql.*;


public class JDBC001
{
	
	
	
		public static void main(String[] args)
		{
			
			
			
			 String url = "jdbc:mysql://localhost:3306/";
		        String user = "root";
		        String password = "admin@123";
			
			
		        try
		        {
		        Class.forName("com.mysql.cj.jdbc.Driver");
		        
		        Connection con = DriverManager.getConnection(url, user, password);
		        
		        System.out.println("Database Connected Successfully.");
		        
		        Statement st=con.createStatement();
		        String query= "create database sit_cse";
		        
		        st.executeUpdate(query);
		        System.out.println("Database Created Successfully.");
		        con.close();
		        
		        }
		        catch(Exception e)
		        {
		        	e.printStackTrace();
		        }
			
		}
	
	
	
	
	
	
	
	
	
}