{
  Move "[Unique]" prefix from FULL to EditorID
  
  Removes the "[Unique]" prefix from the display name (FULL) and adds it 
  to the EditorID (EDID) instead.
}
unit MoveUniquePrefixToEditorID;

var
  processedCount: integer;
  skippedCount: integer;

//===========================================================================
// Initialize - called before processing
function Initialize: integer;
begin
  Result := 0;
  processedCount := 0;
  skippedCount := 0;
  
  AddMessage('============================================');
  AddMessage('Moving "[Unique]" prefix from FULL to EditorID');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  fullElement: IInterface;
  edidElement: IInterface;
  fullName: string;
  editorID: string;
  newFullName: string;
  newEditorID: string;
  prefix: string;
begin
  Result := 0;
  
  prefix := '[Unique]';
  
  // Get the FULL element (display name)
  fullElement := ElementBySignature(e, 'FULL');
  
  if not Assigned(fullElement) then begin
    AddMessage('Skipped ' + Name(e) + ' - no FULL field');
    Inc(skippedCount);
    Exit;
  end;
  
  // Get the EDID element (EditorID)
  edidElement := ElementBySignature(e, 'EDID');
  
  if not Assigned(edidElement) then begin
    AddMessage('Skipped ' + Name(e) + ' - no EDID field');
    Inc(skippedCount);
    Exit;
  end;
  
  // Get current values
  fullName := GetEditValue(fullElement);
  editorID := GetEditValue(edidElement);
  
  // Check if FULL has the prefix
  if not StartsText(prefix, fullName) then begin
    AddMessage('Skipped ' + Name(e) + ' - FULL does not have "[Unique]" prefix');
    Inc(skippedCount);
    Exit;
  end;
  
  // Check if EditorID already has the prefix
  if StartsText(prefix, editorID) then begin
    AddMessage('Skipped ' + Name(e) + ' - EditorID already has "[Unique]" prefix');
    Inc(skippedCount);
    Exit;
  end;
  
  // Remove prefix from FULL
  newFullName := Copy(fullName, Length(prefix) + 1, Length(fullName));
  newFullName := Trim(newFullName);
  
  // Add prefix to EditorID
  newEditorID := prefix + editorID;
  
  // Apply changes
  SetEditValue(fullElement, newFullName);
  SetEditValue(edidElement, newEditorID);
  
  AddMessage('Updated: ' + Name(e));
  AddMessage('  FULL: ' + fullName + ' -> ' + newFullName);
  AddMessage('  EDID: ' + editorID + ' -> ' + newEditorID);
  Inc(processedCount);
end;

//===========================================================================
// Finalize - called after processing
function Finalize: integer;
begin
  Result := 0;
  
  AddMessage('');
  AddMessage('============================================');
  AddMessage('Processing complete!');
  AddMessage(Format('Records updated: %d', [processedCount]));
  AddMessage(Format('Records skipped: %d', [skippedCount]));
  AddMessage('============================================');
end;

end.
