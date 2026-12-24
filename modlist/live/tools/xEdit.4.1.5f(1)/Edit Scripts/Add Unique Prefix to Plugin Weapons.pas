{
  Add "[Unique]" prefix to selected records
  
  Adds the "[Unique]" prefix to the FULL name of selected records.
}
unit AddUniquePrefixToPlugin;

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
  AddMessage('Adding "[Unique]" prefix to selected records');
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
  
  prefix := '[Unique]';
  
  // Get the FULL element (display name)
  fullElement := ElementBySignature(e, 'FULL');
  
  if not Assigned(fullElement) then begin
    AddMessage('Skipped ' + Name(e) + ' - no FULL field');
    Inc(skippedCount);
    Exit;
  end;
  
  // Get current name
  fullName := GetEditValue(fullElement);
  
  // Skip if already has the prefix
  if StartsText(prefix, fullName) then begin
    AddMessage('Skipped ' + Name(e) + ' - already has "[Unique]" prefix');
    Inc(skippedCount);
    Exit;
  end;
  
  // Add prefix
  newName := prefix + ' ' + fullName;
  SetEditValue(fullElement, newName);
  
  AddMessage('Updated: ' + fullName + ' -> ' + newName);
  Inc(processedCount);
end;

//===========================================================================
// Finalize - called after processing
function Finalize: integer;
begin
  Result := 0;
  
  AddMessage('============================================');
  AddMessage('Processing complete!');
  AddMessage(Format('Records updated: %d', [processedCount]));
  AddMessage(Format('Records skipped: %d', [skippedCount]));
  AddMessage('============================================');
end;

end.
