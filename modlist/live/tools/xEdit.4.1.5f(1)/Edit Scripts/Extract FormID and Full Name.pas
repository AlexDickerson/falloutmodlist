{
  Extract FormID and Full Name
  
  Extracts the FormID and Full Name (FULL field) from selected records.
  Results are output to the Messages tab.
}
unit ExtractFormIDAndName;

var
  OutputList: TStringList;

//===========================================================================
// Initialize - called before processing
function Initialize: integer;
begin
  Result := 0;
  OutputList := TStringList.Create;
  
  AddMessage('============================================');
  AddMessage('Extracting FormID and Full Name');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  formID: string;
  fullName: string;
  edid: string;
  sig: string;
  fullElement: IInterface;
begin
  Result := 0;
  
  sig := Signature(e);
  
  // Skip header records
  if sig = 'TES4' then
    Exit;
  
  // Get FormID (8 digit hex)
  formID := IntToHex(GetLoadOrderFormID(e), 8);
  
  // Get Editor ID
  edid := EditorID(e);
  if edid = '' then
    edid := '(no EDID)';
  
  // Get Full Name (FULL field)
  fullElement := ElementByPath(e, 'FULL');
  if Assigned(fullElement) then
    fullName := GetEditValue(fullElement)
  else
    fullName := '(no FULL name)';
  
  // Add to output list
  OutputList.Add(formID + ' | ' + fullName + ' | ' + edid + ' | ' + sig);
end;

//===========================================================================
// Finalize - called after processing all records
function Finalize: integer;
var
  i: integer;
begin
  Result := 0;
  
  AddMessage('FormID   | Full Name | Editor ID | Type');
  AddMessage('---------|-----------|-----------|-----');
  
  for i := 0 to OutputList.Count - 1 do
    AddMessage(OutputList[i]);
  
  AddMessage('');
  AddMessage('============================================');
  AddMessage('Extracted ' + IntToStr(OutputList.Count) + ' record(s)');
  AddMessage('============================================');
  
  OutputList.Free;
end;

end.
