{
  Log Record Weight
  
  Logs the weight value of selected records to the Messages tab.
}
unit LogRecordWeight;

//===========================================================================
// Initialize
function Initialize: integer;
begin
  Result := 0;
  AddMessage('============================================');
  AddMessage('Logging Record Weights');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Process each selected record
function Process(e: IInterface): integer;
var
  weightElement: IInterface;
  fullElement: IInterface;
  weightValue: string;
  fullName: string;
  editorID: string;
  formID: string;
  recordSig: string;
begin
  Result := 0;
  
  recordSig := Signature(e);
  
  // Skip header records
  if recordSig = 'TES4' then
    Exit;
  
  formID := IntToHex(GetLoadOrderFormID(e), 8);
  editorID := EditorID(e);
  if editorID = '' then
    editorID := '(no EDID)';
  
  // Get full name
  fullElement := ElementByPath(e, 'FULL');
  if Assigned(fullElement) then
    fullName := GetEditValue(fullElement)
  else
    fullName := '(no name)';
  
  // Try to find weight in common locations
  weightElement := ElementByPath(e, 'DATA\Weight');
  if not Assigned(weightElement) then
    weightElement := ElementByPath(e, 'Weight');
  
  if Assigned(weightElement) then begin
    weightValue := GetEditValue(weightElement);
    AddMessage('[' + recordSig + '] ' + fullName + ' | ' + editorID + ' (' + formID + ') - Weight: ' + weightValue);
  end else begin
    AddMessage('[' + recordSig + '] ' + fullName + ' | ' + editorID + ' (' + formID + ') - No weight field found');
  end;
end;

//===========================================================================
// Finalize
function Finalize: integer;
begin
  Result := 0;
  AddMessage('');
  AddMessage('============================================');
  AddMessage('Done');
  AddMessage('============================================');
end;

end.
