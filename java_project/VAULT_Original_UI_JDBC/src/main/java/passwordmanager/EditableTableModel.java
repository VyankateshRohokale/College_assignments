package passwordmanager;
import javax.swing.table.DefaultTableModel;

public class EditableTableModel extends DefaultTableModel {
    public EditableTableModel(Object[] columns) {
        super(columns, 0);
    }

    @Override
    public boolean isCellEditable(int row, int column) {
        return false;
    }
}

