import java.util.*;

class EmployeePayroll
{

    Integer employeeId;
      Double basicSalary;
        Double bonus;

    EmployeePayroll(Integer employeeId, Double basicSalary, Double bonus) 
    {
          this.employeeId = employeeId;
            this.basicSalary = basicSalary;
        this.bonus = bonus;
    }

    void calculateSalary()
    {

        Double grossSalary = basicSalary + bonus;
          Double annualSalary = grossSalary * 12;

          System.out.println("\nEmployee ID: " + employeeId);
        System.out.println("Basic Salary: " + basicSalary);
          System.out.println("Bonus: " + bonus);
          System.out.println("Gross Salary: " + grossSalary);
        System.out.println("Annual Salary: " + annualSalary);
    }
}

public class Demo2
{

    public static void main(String[] args)
    {

        Scanner sc = new Scanner(System.in);

           System.out.println("Enter Employee ID: ");
        String id = sc.nextLine();

           System.out.println("Enter Basic Salary: ");
        String salary = sc.nextLine();

        System.out.println("Enter Bonus: ");
          String bonus = sc.nextLine();

           Integer employeeId = Integer.valueOf(id);
        
        Double basicSalary = Double.valueOf(salary);
       
           Double bonusAmount = Double.valueOf(bonus);

        EmployeePayroll employee = new EmployeePayroll(employeeId, basicSalary, bonusAmount);
 
          employee.calculateSalary();

        sc.close();
    }
}