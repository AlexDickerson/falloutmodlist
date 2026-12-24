{
  Export selected records with DNAM properties
  
  Exports selected records and their DNAM subrecord properties to a JSON file
  for consumption by AI agents or other tools.
}
unit ExportRecordsDNAM;

var
  outputList: TStringList;
  recordCount: integer;

//===========================================================================
// Initialize - called before processing
function Initialize: integer;
begin
  Result := 0;
  outputList := TStringList.Create;
  recordCount := 0;
  
  // Start JSON array
  outputList.Add('[');
  
  AddMessage('============================================');
  AddMessage('Exporting records with DNAM properties');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Escape string for JSON
function EscapeJSON(s: string): string;
begin
  Result := StringReplace(s, '\', '\\', [rfReplaceAll]);
  Result := StringReplace(Result, '"', '\"', [rfReplaceAll]);
  Result := StringReplace(Result, #13, '\r', [rfReplaceAll]);
  Result := StringReplace(Result, #10, '\n', [rfReplaceAll]);
  Result := StringReplace(Result, #9, '\t', [rfReplaceAll]);
end;

//===========================================================================
// Check if field should be exported
function ShouldExportField(fieldName: string): boolean;
begin
  Result := False;
  
  // Only export specific fields
  if SameText(fieldName, 'Damage - Base') then Result := True
  else if SameText(fieldName, 'Ammo') then Result := True
  else if SameText(fieldName, 'Min Range') then Result := True
  else if SameText(fieldName, 'Max Range') then Result := True
  else if SameText(fieldName, 'Attack Delay') then Result := True
  else if SameText(fieldName, 'Capacity') then Result := True
  else if SameText(fieldName, 'Animation Attack Seconds') then Result := True;
end;

//===========================================================================
// Export element tree recursively
procedure ExportElementTree(e: IInterface; indent: string; var output: TStringList; var itemCount: integer);
var
  i: integer;
  childElement: IInterface;
  elementName: string;
  elementValue: string;
  childCount: integer;
  lastLine: string;
begin
  if not Assigned(e) then
    Exit;
  
  childCount := ElementCount(e);
  
  for i := 0 to childCount - 1 do begin
    childElement := ElementByIndex(e, i);
    if not Assigned(childElement) then
      Continue;
      
    elementName := Name(childElement);
    
    // Skip fields we don't want to export
    if not ShouldExportField(elementName) then
      Continue;
    
    // Check if child has its own children
    if ElementCount(childElement) > 0 then begin
      // Nested structure
      if itemCount > 0 then begin
        lastLine := output[output.Count - 1];
        output[output.Count - 1] := lastLine + ',';
      end;
      output.Add(indent + '"' + EscapeJSON(elementName) + '": {');
      itemCount := 0;
      ExportElementTree(childElement, indent + '  ', output, itemCount);
      output.Add(indent + '}');
      itemCount := itemCount + 1;
    end
    else begin
      // Simple value
      elementValue := GetEditValue(childElement);
      
      if itemCount > 0 then begin
        lastLine := output[output.Count - 1];
        output[output.Count - 1] := lastLine + ',';
      end;
      output.Add(indent + '"' + EscapeJSON(elementName) + '": "' + EscapeJSON(elementValue) + '"');
      itemCount := itemCount + 1;
    end;
  end;
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  edid: string;
  fullName: string;
  formID: string;
  dnamElement: IInterface;
  fullElement: IInterface;
  edidElement: IInterface;
  itemCount: integer;
begin
  Result := 0;
  
  // Skip header records
  if Signature(e) = 'TES4' then
    Exit;
  
  // Add comma before record if not first
  if recordCount > 0 then
    outputList.Add(',');
  
  // Start record object
  outputList.Add('  {');
  
  // Get FormID
  formID := IntToHex(GetLoadOrderFormID(e), 8);
  outputList.Add('    "FormID": "' + formID + '",');
  
  // Get EditorID
  edidElement := ElementBySignature(e, 'EDID');
  if Assigned(edidElement) then
    edid := GetEditValue(edidElement)
  else
    edid := '';
  outputList.Add('    "EditorID": "' + EscapeJSON(edid) + '",');
  
  // Get Full Name
  fullElement := ElementBySignature(e, 'FULL');
  if Assigned(fullElement) then
    fullName := GetEditValue(fullElement)
  else
    fullName := '';
  outputList.Add('    "FullName": "' + EscapeJSON(fullName) + '",');
  
  // Get DNAM fields directly (no DNAM wrapper)
  dnamElement := ElementBySignature(e, 'DNAM');
  if Assigned(dnamElement) then begin
    if ElementCount(dnamElement) > 0 then begin
      // Export DNAM fields directly into the main object
      itemCount := 0;
      ExportElementTree(dnamElement, '    ', outputList, itemCount);
    end;
  end;
  
  // End record object
  outputList.Add('  }');
  
  Inc(recordCount);
  AddMessage('Exported: ' + edid);
end;

//===========================================================================
// Finalize - called after processing all records
function Finalize: integer;
var
  filename: string;
begin
  Result := 0;
  
  // End JSON array
  outputList.Add(']');
  
  // Save to file
  filename := ProgramPath + 'Edit Scripts\exported_records.json';
  AddMessage('');
  AddMessage('Saving to: ' + filename);
  
  try
    outputList.SaveToFile(filename);
    AddMessage('');
    AddMessage('============================================');
    AddMessage('Successfully exported ' + IntToStr(recordCount) + ' record(s)');
    AddMessage('============================================');
  except
    on E: Exception do begin
      AddMessage('ERROR: Failed to save file - ' + E.Message);
    end;
  end;
  
  outputList.Free;
end;

end.
