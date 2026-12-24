{
  Export Data Properties of Selected Records
  
  Exports all data properties from selected records to a JSON file.
  This script recursively exports all elements, their names, values, and paths.
  The output file is saved to Edit Scripts folder.
}
unit ExportDataProperties;

var
  outputList: TStringList;
  recordCount: integer;
  exportFileName: string;

//===========================================================================
// Initialize - called before processing
function Initialize: integer;
begin
  Result := 0;
  outputList := TStringList.Create;
  recordCount := 0;
  
  // Set output filename with timestamp
  exportFileName := ScriptsPath + 'exported_data_properties.json';
  
  // Start JSON array
  outputList.Add('[');
  
  AddMessage('============================================');
  AddMessage('Exporting Data Properties');
  AddMessage('============================================');
  AddMessage('Output file: ' + exportFileName);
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
// Export element tree recursively
procedure ExportElementTree(e: IInterface; indent: string; var output: TStringList);
var
  i: integer;
  childElement: IInterface;
  elementName: string;
  elementValue: string;
  elementPath: string;
  childCount: integer;
  isLastChild: boolean;
begin
  if not Assigned(e) then
    Exit;
  
  childCount := ElementCount(e);
  elementName := Name(e);
  elementPath := Path(e);
  elementValue := GetEditValue(e);
  
  // If element has no children, export it as a property
  if (childCount = 0) then begin
    // Only export if there's an actual value
    if elementValue <> '' then begin
      output.Add(indent + '"' + EscapeJSON(elementName) + '": {');
      output.Add(indent + '  "value": "' + EscapeJSON(elementValue) + '",');
      output.Add(indent + '  "path": "' + EscapeJSON(elementPath) + '"');
      output.Add(indent + '},');
    end;
  end
  // If element has children, recurse into them
  else begin
    // Check if this is a container element (like DNAM, DATA, etc.)
    if childCount > 0 then begin
      output.Add(indent + '"' + EscapeJSON(elementName) + '": {');
      
      // Add child properties
      for i := 0 to childCount - 1 do begin
        childElement := ElementByIndex(e, i);
        if Assigned(childElement) then begin
          ExportElementTree(childElement, indent + '  ', output);
        end;
      end;
      
      // Remove trailing comma from last property if exists
      if output.Count > 0 then begin
        if EndsText(',', output[output.Count - 1]) then
          output[output.Count - 1] := Copy(output[output.Count - 1], 1, Length(output[output.Count - 1]) - 1);
      end;
      
      output.Add(indent + '},');
    end;
  end;
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  formID: string;
  editorID: string;
  fullName: string;
  recordSignature: string;
  fullElement: IInterface;
begin
  Result := 0;
  
  recordSignature := Signature(e);
  
  // Skip header records
  if recordSignature = 'TES4' then
    Exit;
  
  // Add comma before record if not first
  if recordCount > 0 then
    outputList.Add('  ,');
  
  // Start record object
  outputList.Add('  {');
  
  // Get basic record info
  formID := IntToHex(GetLoadOrderFormID(e), 8);
  editorID := EditorID(e);
  
  fullElement := ElementByPath(e, 'FULL');
  if Assigned(fullElement) then
    fullName := GetEditValue(fullElement)
  else
    fullName := '';
  
  // Export basic metadata
  outputList.Add('    "FormID": "' + formID + '",');
  outputList.Add('    "EditorID": "' + EscapeJSON(editorID) + '",');
  outputList.Add('    "Signature": "' + recordSignature + '",');
  
  if fullName <> '' then
    outputList.Add('    "FullName": "' + EscapeJSON(fullName) + '",');
  
  outputList.Add('    "File": "' + EscapeJSON(GetFileName(GetFile(e))) + '",');
  outputList.Add('    "Properties": {');
  
  // Export all elements recursively
  ExportElementTree(e, '      ', outputList);
  
  // Remove trailing comma from last property if exists
  if outputList.Count > 0 then begin
    if EndsText(',', outputList[outputList.Count - 1]) then
      outputList[outputList.Count - 1] := Copy(outputList[outputList.Count - 1], 1, Length(outputList[outputList.Count - 1]) - 1);
  end;
  
  outputList.Add('    }');
  outputList.Add('  }');
  
  recordCount := recordCount + 1;
  
  AddMessage('Exported: [' + recordSignature + '] ' + editorID + ' (' + formID + ')');
end;

//===========================================================================
// Finalize - called after processing all records
function Finalize: integer;
begin
  Result := 0;
  
  // Close JSON array
  outputList.Add(']');
  
  // Save to file
  try
    outputList.SaveToFile(exportFileName);
    AddMessage('');
    AddMessage('============================================');
    AddMessage('Export Complete!');
    AddMessage('Records exported: ' + IntToStr(recordCount));
    AddMessage('Output file: ' + exportFileName);
    AddMessage('============================================');
  except
    on E: Exception do begin
      AddMessage('ERROR: Failed to save file - ' + E.Message);
      Result := 1;
    end;
  end;
  
  outputList.Free;
end;

end.
