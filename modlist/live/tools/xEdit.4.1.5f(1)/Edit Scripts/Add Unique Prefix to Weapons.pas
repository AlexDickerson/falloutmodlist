{
  Add "[Unique]" prefix to unique weapons
  
  Adds the "[Unique]" prefix to weapons that have the "FeaturedItem" keyword
  or contain "unique" in their name or EditorID.
}
unit AddUniquePrefix;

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
  AddMessage('Adding "[Unique]" prefix to unique weapons');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Check if record has FeaturedItem keyword
function HasFeaturedItemKeyword(e: IInterface): boolean;
var
  keywords: IInterface;
  i: integer;
  keyword: IInterface;
  keywordName: string;
begin
  Result := False;
  
  // Get KWDA (Keywords) element
  keywords := ElementByPath(e, 'KWDA');
  if not Assigned(keywords) then
    Exit;
  
  // Check each keyword
  for i := 0 to ElementCount(keywords) - 1 do begin
    keyword := LinksTo(ElementByIndex(keywords, i));
    if Assigned(keyword) then begin
      keywordName := EditorID(keyword);
      if SameText(keywordName, 'FeaturedItem') then begin
        Result := True;
        Exit;
      end;
    end;
  end;
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  fullElement: IInterface;
  edidElement: IInterface;
  fullName: string;
  editorID: string;
  newName: string;
  prefix: string;
  isUnique: boolean;
  reason: string;
begin
  Result := 0;
  
  prefix := '[Unique]';
  isUnique := False;
  reason := '';
  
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
  
  // Get EditorID from EDID element
  edidElement := ElementBySignature(e, 'EDID');
  if Assigned(edidElement) then
    editorID := GetEditValue(edidElement)
  else
    editorID := '';
  
  // Check if has FeaturedItem keyword
  if HasFeaturedItemKeyword(e) then begin
    isUnique := True;
    reason := 'has FeaturedItem keyword';
  end
  // Check if name contains "unique"
  else if Pos('unique', LowerCase(fullName)) > 0 then begin
    isUnique := True;
    reason := 'name contains "unique"';
  end
  // Check if EditorID contains "unique"
  else if Pos('unique', LowerCase(editorID)) > 0 then begin
    isUnique := True;
    reason := 'EditorID contains "unique"';
  end;
  
  // Add prefix if weapon is unique
  if isUnique then begin
    newName := prefix + ' ' + fullName;
    SetEditValue(fullElement, newName);
    
    AddMessage('Updated: ' + fullName + ' -> ' + newName + ' (' + reason + ')');
    Inc(processedCount);
  end
  else begin
    AddMessage('Skipped ' + Name(e) + ' - not unique (EDID: ' + editorID + ')');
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
