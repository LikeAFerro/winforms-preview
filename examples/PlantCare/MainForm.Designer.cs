namespace PlantCare;

partial class MainForm
{
    /// <summary>
    ///  Required designer variable.
    /// </summary>
    private System.ComponentModel.IContainer components = null;

    /// <summary>
    ///  Clean up any resources being used.
    /// </summary>
    protected override void Dispose(bool disposing)
    {
        if (disposing && (components != null))
        {
            components.Dispose();
        }
        base.Dispose(disposing);
    }

    #region Windows Form Designer generated code

    /// <summary>
    ///  Required method for Designer support - do not modify
    ///  the contents of this method with the code editor.
    /// </summary>
    private void InitializeComponent()
    {
        components = new System.ComponentModel.Container();
        menuStrip1 = new MenuStrip();
        fileToolStripMenuItem = new ToolStripMenuItem();
        exitToolStripMenuItem = new ToolStripMenuItem();
        helpToolStripMenuItem = new ToolStripMenuItem();
        grpPlant = new GroupBox();
        lblName = new Label();
        txtName = new TextBox();
        lblRoom = new Label();
        cmbRoom = new ComboBox();
        lblDays = new Label();
        nudDays = new NumericUpDown();
        pnlLight = new Panel();
        rdoSun = new RadioButton();
        rdoShade = new RadioButton();
        chkIndoor = new CheckBox();
        btnAdd = new Button();
        lblList = new Label();
        lstPlants = new ListBox();
        btnRemove = new Button();
        lblWater = new Label();
        prgWater = new ProgressBar();
        tmrReminder = new System.Windows.Forms.Timer(components);
        menuStrip1.SuspendLayout();
        grpPlant.SuspendLayout();
        ((System.ComponentModel.ISupportInitialize)nudDays).BeginInit();
        pnlLight.SuspendLayout();
        SuspendLayout();
        // 
        // menuStrip1
        // 
        menuStrip1.Items.AddRange(new ToolStripItem[] { fileToolStripMenuItem, helpToolStripMenuItem });
        menuStrip1.Location = new Point(0, 0);
        menuStrip1.Name = "menuStrip1";
        menuStrip1.Size = new Size(560, 24);
        menuStrip1.TabIndex = 0;
        // 
        // fileToolStripMenuItem
        // 
        fileToolStripMenuItem.DropDownItems.AddRange(new ToolStripItem[] { exitToolStripMenuItem });
        fileToolStripMenuItem.Name = "fileToolStripMenuItem";
        fileToolStripMenuItem.Size = new Size(37, 20);
        fileToolStripMenuItem.Text = "&File";
        // 
        // exitToolStripMenuItem
        // 
        exitToolStripMenuItem.Name = "exitToolStripMenuItem";
        exitToolStripMenuItem.Size = new Size(93, 22);
        exitToolStripMenuItem.Text = "E&xit";
        exitToolStripMenuItem.Click += exitToolStripMenuItem_Click;
        // 
        // helpToolStripMenuItem
        // 
        helpToolStripMenuItem.Name = "helpToolStripMenuItem";
        helpToolStripMenuItem.Size = new Size(44, 20);
        helpToolStripMenuItem.Text = "&Help";
        // 
        // grpPlant
        // 
        grpPlant.Controls.Add(btnAdd);
        grpPlant.Controls.Add(chkIndoor);
        grpPlant.Controls.Add(pnlLight);
        grpPlant.Controls.Add(nudDays);
        grpPlant.Controls.Add(lblDays);
        grpPlant.Controls.Add(cmbRoom);
        grpPlant.Controls.Add(lblRoom);
        grpPlant.Controls.Add(txtName);
        grpPlant.Controls.Add(lblName);
        grpPlant.Location = new Point(12, 36);
        grpPlant.Name = "grpPlant";
        grpPlant.Size = new Size(290, 264);
        grpPlant.TabIndex = 1;
        grpPlant.TabStop = false;
        grpPlant.Text = "New plant";
        // 
        // lblName
        // 
        lblName.AutoSize = true;
        lblName.Location = new Point(14, 31);
        lblName.Name = "lblName";
        lblName.Size = new Size(39, 15);
        lblName.TabIndex = 0;
        lblName.Text = "Name";
        // 
        // txtName
        // 
        txtName.Location = new Point(110, 28);
        txtName.MaxLength = 40;
        txtName.Name = "txtName";
        txtName.PlaceholderText = "e.g. Basil";
        txtName.Size = new Size(164, 23);
        txtName.TabIndex = 1;
        // 
        // lblRoom
        // 
        lblRoom.AutoSize = true;
        lblRoom.Location = new Point(14, 64);
        lblRoom.Name = "lblRoom";
        lblRoom.Size = new Size(39, 15);
        lblRoom.TabIndex = 2;
        lblRoom.Text = "Room";
        // 
        // cmbRoom
        // 
        cmbRoom.DropDownStyle = ComboBoxStyle.DropDownList;
        cmbRoom.FormattingEnabled = true;
        cmbRoom.Items.AddRange(new object[] { "Kitchen", "Balcony", "Study" });
        cmbRoom.Location = new Point(110, 61);
        cmbRoom.Name = "cmbRoom";
        cmbRoom.Size = new Size(164, 23);
        cmbRoom.TabIndex = 3;
        // 
        // lblDays
        // 
        lblDays.AutoSize = true;
        lblDays.Location = new Point(14, 97);
        lblDays.Name = "lblDays";
        lblDays.Size = new Size(65, 15);
        lblDays.TabIndex = 4;
        lblDays.Text = "Every (days)";
        // 
        // nudDays
        // 
        nudDays.Location = new Point(110, 94);
        nudDays.Maximum = new decimal(new int[] { 60, 0, 0, 0 });
        nudDays.Minimum = new decimal(new int[] { 1, 0, 0, 0 });
        nudDays.Name = "nudDays";
        nudDays.Size = new Size(70, 23);
        nudDays.TabIndex = 5;
        nudDays.Value = new decimal(new int[] { 3, 0, 0, 0 });
        // 
        // pnlLight
        // 
        pnlLight.BackColor = Color.Honeydew;
        pnlLight.BorderStyle = BorderStyle.FixedSingle;
        pnlLight.Controls.Add(rdoShade);
        pnlLight.Controls.Add(rdoSun);
        pnlLight.Location = new Point(14, 130);
        pnlLight.Name = "pnlLight";
        pnlLight.Size = new Size(260, 40);
        pnlLight.TabIndex = 6;
        // 
        // rdoSun
        // 
        rdoSun.AutoSize = true;
        rdoSun.Checked = true;
        rdoSun.Location = new Point(12, 9);
        rdoSun.Name = "rdoSun";
        rdoSun.Size = new Size(70, 19);
        rdoSun.TabIndex = 0;
        rdoSun.TabStop = true;
        rdoSun.Text = "Full sun";
        rdoSun.UseVisualStyleBackColor = false;
        // 
        // rdoShade
        // 
        rdoShade.AutoSize = true;
        rdoShade.Location = new Point(130, 9);
        rdoShade.Name = "rdoShade";
        rdoShade.Size = new Size(90, 19);
        rdoShade.TabIndex = 1;
        rdoShade.Text = "Half shade";
        rdoShade.UseVisualStyleBackColor = false;
        // 
        // chkIndoor
        // 
        chkIndoor.AutoSize = true;
        chkIndoor.Checked = true;
        chkIndoor.CheckState = CheckState.Checked;
        chkIndoor.Location = new Point(14, 186);
        chkIndoor.Name = "chkIndoor";
        chkIndoor.Size = new Size(100, 19);
        chkIndoor.TabIndex = 7;
        chkIndoor.Text = "Keep indoors";
        chkIndoor.UseVisualStyleBackColor = true;
        // 
        // btnAdd
        // 
        btnAdd.BackColor = Color.SeaGreen;
        btnAdd.FlatStyle = FlatStyle.Flat;
        btnAdd.Font = new Font("Segoe UI", 9F, FontStyle.Bold, GraphicsUnit.Point, 0);
        btnAdd.ForeColor = Color.White;
        btnAdd.Location = new Point(154, 220);
        btnAdd.Name = "btnAdd";
        btnAdd.Size = new Size(120, 30);
        btnAdd.TabIndex = 8;
        btnAdd.Text = "&Add plant";
        btnAdd.UseVisualStyleBackColor = false;
        btnAdd.Click += btnAdd_Click;
        // 
        // lblList
        // 
        lblList.AutoSize = true;
        lblList.Location = new Point(318, 36);
        lblList.Name = "lblList";
        lblList.Size = new Size(60, 15);
        lblList.TabIndex = 2;
        lblList.Text = "My plants";
        // 
        // lstPlants
        // 
        lstPlants.FormattingEnabled = true;
        lstPlants.ItemHeight = 15;
        lstPlants.Items.AddRange(new object[] { "Basil", "Aloe", "Monstera" });
        lstPlants.Location = new Point(318, 58);
        lstPlants.Name = "lstPlants";
        lstPlants.Size = new Size(230, 139);
        lstPlants.TabIndex = 3;
        lstPlants.SelectedIndexChanged += lstPlants_SelectedIndexChanged;
        // 
        // btnRemove
        // 
        btnRemove.Enabled = false;
        btnRemove.Location = new Point(438, 206);
        btnRemove.Name = "btnRemove";
        btnRemove.Size = new Size(110, 28);
        btnRemove.TabIndex = 4;
        btnRemove.Text = "Remove";
        btnRemove.UseVisualStyleBackColor = true;
        btnRemove.Click += btnRemove_Click;
        // 
        // lblWater
        // 
        lblWater.AutoSize = true;
        lblWater.Location = new Point(318, 254);
        lblWater.Name = "lblWater";
        lblWater.Size = new Size(95, 15);
        lblWater.TabIndex = 5;
        lblWater.Text = "Water in the can";
        // 
        // prgWater
        // 
        prgWater.Location = new Point(318, 276);
        prgWater.Name = "prgWater";
        prgWater.Size = new Size(230, 23);
        prgWater.TabIndex = 6;
        prgWater.Value = 65;
        // 
        // tmrReminder
        // 
        tmrReminder.Enabled = true;
        tmrReminder.Interval = 60000;
        tmrReminder.Tick += tmrReminder_Tick;
        // 
        // MainForm
        // 
        AutoScaleDimensions = new SizeF(7F, 15F);
        AutoScaleMode = AutoScaleMode.Font;
        ClientSize = new Size(560, 312);
        Controls.Add(prgWater);
        Controls.Add(lblWater);
        Controls.Add(btnRemove);
        Controls.Add(lstPlants);
        Controls.Add(lblList);
        Controls.Add(grpPlant);
        Controls.Add(menuStrip1);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MainMenuStrip = menuStrip1;
        MaximizeBox = false;
        Name = "MainForm";
        StartPosition = FormStartPosition.CenterScreen;
        Text = "Plant Care";
        menuStrip1.ResumeLayout(false);
        menuStrip1.PerformLayout();
        grpPlant.ResumeLayout(false);
        grpPlant.PerformLayout();
        ((System.ComponentModel.ISupportInitialize)nudDays).EndInit();
        pnlLight.ResumeLayout(false);
        pnlLight.PerformLayout();
        ResumeLayout(false);
        PerformLayout();
    }

    #endregion

    private MenuStrip menuStrip1;
    private ToolStripMenuItem fileToolStripMenuItem;
    private ToolStripMenuItem exitToolStripMenuItem;
    private ToolStripMenuItem helpToolStripMenuItem;
    private GroupBox grpPlant;
    private Label lblName;
    private TextBox txtName;
    private Label lblRoom;
    private ComboBox cmbRoom;
    private Label lblDays;
    private NumericUpDown nudDays;
    private Panel pnlLight;
    private RadioButton rdoSun;
    private RadioButton rdoShade;
    private CheckBox chkIndoor;
    private Button btnAdd;
    private Label lblList;
    private ListBox lstPlants;
    private Button btnRemove;
    private Label lblWater;
    private ProgressBar prgWater;
    private System.Windows.Forms.Timer tmrReminder;
}
