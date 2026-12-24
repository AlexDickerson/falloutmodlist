{
  Copy WEAP Records to New Plugin
  
  Copies all WEAP (weapon) records from selected plugins into a new plugin.
  Select multiple plugins in the left panel, then run this script via 
  "Apply Script" in the right-click menu.
}
unit CopyWEAPRecords;

var
  TargetFile: IInterface;
  ProcessedCount: integer;

//===========================================================================
// Initialize - called before processing
function Initialize: integer;
var
  frm: TForm;
  clb: TCheckListBox;
  i: integer;
begin
  Result := 0;
  ProcessedCount := 0;
  
  // Ask user where to copy records
  frm := frmFileSelect;
  try
    frm.Caption := 'Select destination plugin';
    clb := TCheckListBox(frm.FindComponent('CheckListBox1'));
    clb.Items.Add('<new file>');
    
    // Add existing files as options
    for i := 0 to Pred(FileCount) do
      clb.Items.InsertObject(1, GetFileName(FileByIndex(i)), FileByIndex(i));
    
    if frm.ShowModal <> mrOk then begin
      Result := 1;
      Exit;
    end;
    
    // Get selected destination
    for i := 0 to Pred(clb.Items.Count) do
      if clb.Checked[i] then begin
        if i = 0 then 
          TargetFile := AddNewFile 
        else
          TargetFile := ObjectToElement(clb.Items.Objects[i]);
        Break;
      end;
  finally
    frm.Free;
  end;
  
  if not Assigned(TargetFile) then begin
    AddMessage('No destination file selected. Aborting.');
    Result := 1;
    Exit;
  end;
  
  AddMessage('Destination plugin: ' + GetFileName(TargetFile));
  AddMessage('Starting to copy WEAP records...');
  AddMessage('');
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  SourceFile: IInterface;
  WeaponGroup: IInterface;
  i: integer;
  rec: IInterface;
begin
  Result := 0;
  
  // Skip if this is the header record
  if Signature(e) = 'TES4' then
    Exit;
  
  // If user selected entire plugin files, process all WEAP records in them
  if Signature(e) = 'TES4' then begin
    SourceFile := GetFile(e);
    WeaponGroup := GroupBySignature(SourceFile, 'WEAP');
    
    if Assigned(WeaponGroup) then begin
      AddMessage('Processing WEAP records from: ' + GetFileName(SourceFile));
      
      for i := 0 to Pred(ElementCount(WeaponGroup)) do begin
        rec := ElementByIndex(WeaponGroup, i);
        
        // Skip if this record already exists in target
        if not Assigned(RecordByFormID(TargetFile, GetLoadOrderFormID(rec), True)) then begin
          AddRequiredElementMasters(rec, TargetFile, False);
          wbCopyElementToFile(rec, TargetFile, False, True);
          Inc(ProcessedCount);
        end;
      end;
    end;
  end
  // If user selected individual WEAP records, process them
  else if Signature(e) = 'WEAP' then begin
    // Get the winning override (final patched version)
    rec := WinningOverride(e);
    
    // Skip if this record already exists in target
    if not Assigned(RecordByFormID(TargetFile, GetLoadOrderFormID(rec), True)) then begin
      AddRequiredElementMasters(rec, TargetFile, False);
      wbCopyElementToFile(rec, TargetFile, False, True);
      Inc(ProcessedCount);
      AddMessage('Copied: ' + EditorID(rec) + ' [' + IntToHex(FormID(rec), 8) + ']');
    end;
  end;
end;

//===========================================================================
// Finalize - called after processing all records
function Finalize: integer;
begin
  Result := 0;
  AddMessage('');
  AddMessage('Done! Copied ' + IntToStr(ProcessedCount) + ' WEAP record(s) to ' + GetFileName(TargetFile));
end;

end.
