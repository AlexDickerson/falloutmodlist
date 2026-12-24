{
  Remove "[Weapon]" prefix from weapon names
  
  Removes the "[Weapon]" prefix from the FULL (display name) field
  of selected weapon records.
}
unit RemoveWeaponPrefix;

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
  AddMessage('Removing "[Weapon]" prefix from weapon names');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  fullElement: IInterface;
  fullName: string;
  newName: string;
  prefix: string;
begin
  Result := 0;
  
  prefix := '[Weapon]';
  
  // Get the FULL element (display name)
  fullElement := ElementBySignature(e, 'FULL');
  
  if not Assigned(fullElement) then begin
    AddMessage('Skipped ' + Name(e) + ' - no FULL field');
    Inc(skippedCount);
    Exit;
  end;
  
  // Get current name
  fullName := GetEditValue(fullElement);
  
  // Check if name starts with "[Weapon]"
  if StartsText(prefix, fullName) then begin
    // Remove the prefix
    newName := Copy(fullName, Length(prefix) + 1, Length(fullName));
    
    // Trim any leading spaces
    newName := Trim(newName);
    
    // Set the new name
    SetEditValue(fullElement, newName);
    
    AddMessage('Updated: ' + fullName + ' -> ' + newName);
    Inc(processedCount);
  end
  else begin
    AddMessage('Skipped ' + Name(e) + ' - no "[Weapon]" prefix found in: ' + fullName);
    Inc(skippedCount);
  end;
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
