{
  Script to add "[Fictional]" prefix to the Editor ID of selected records
  
  How to use:
  1. Load your plugin in FO4Edit
  2. Select the record(s) you want to modify
  3. Right-click and choose "Apply Script"
  4. Select this script
  5. The selected records will have their Editor IDs prefixed with "[Fictional]"
}

unit AddFictionalPrefix;

function Process(e: IInterface): integer;
var
  editorID: IInterface;
  currentID: string;
begin
  Result := 0;
  
  // Get the EDID - Editor ID element
  editorID := ElementBySignature(e, 'EDID');
  
  // Check if the record has an EDID field
  if Assigned(editorID) then begin
    currentID := GetEditValue(editorID);
    
    // Only add prefix if it doesn't already exist
    if Pos('[Fictional]', currentID) <> 1 then begin
      SetEditValue(editorID, '[Fictional]' + currentID);
      AddMessage('Modified: ' + Name(e) + ' -> [Fictional]' + currentID);
    end else begin
      AddMessage('Skipped (already has prefix): ' + Name(e));
    end;
  end else begin
    AddMessage('Skipped (no Editor ID): ' + Name(e));
  end;
end;

end.
