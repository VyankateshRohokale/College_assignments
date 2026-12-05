
import java.awt.*;
import javax.swing.*;
import java.awt.event.*;

import java.sql.*;
public class JDBC_UI
{
	
	JTextField tfName, tfAge, tfGender,tfCourse,
	tfYear,tfEmail,tfPhone,tfAddress,tfGPA;
	JButton btnInsert,btnFetch,
	btnUpdate,btnDelete,btnOrderBy;
	JTable table;
	DefaultTableModel model;
	JComboBox<String> cbSearchType;
	JTextField tfSearch1, tfSearch2;
	JButton search;
	
	//JDBC Components
	
	Connection con;
	Statement st;
	ResultSet rs;
	
	JDBC_UI()
	{
		
			setTitle("piyush's team management system");
			setSize(1000,1100);
			
			setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
			setLayout(new BorderLayout());
			
			JPanel formPanel = new JPanel(new GridLayout(10,2,5,5));
	}
	
	
	public static void main(String[] args)
	{
		
		
		
		
		
	}
}