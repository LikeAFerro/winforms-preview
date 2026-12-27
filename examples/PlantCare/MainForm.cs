namespace PlantCare;

// Made-up example for winforms-preview.
public partial class MainForm : Form
{
    public MainForm()
    {
        InitializeComponent();
    }

    private void btnAdd_Click(object sender, EventArgs e)
    {
        if (txtName.Text.Trim().Length > 0)
        {
            lstPlants.Items.Add(txtName.Text.Trim());
            txtName.Clear();
        }
    }

    private void btnRemove_Click(object sender, EventArgs e)
    {
        if (lstPlants.SelectedIndex >= 0)
        {
            lstPlants.Items.RemoveAt(lstPlants.SelectedIndex);
        }
    }

    private void lstPlants_SelectedIndexChanged(object sender, EventArgs e)
    {
        btnRemove.Enabled = lstPlants.SelectedIndex >= 0;
    }

    private void tmrReminder_Tick(object sender, EventArgs e)
    {
        prgWater.Value = Math.Max(prgWater.Minimum, prgWater.Value - 1);
    }

    private void exitToolStripMenuItem_Click(object sender, EventArgs e)
    {
        Close();
    }
}
