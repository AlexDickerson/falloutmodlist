{
  Generate six FO4 LVLI records from weapons.json
}

unit UserScript;

var
  OutFile: IwbFile;
  Json: TJsonObject;

// Find a record by signature and editor ID across all loaded files
function FindRecordByEDID(sig, edid: string): IwbMainRecord;
var
  i: Integer;
  grp: IwbGroupRecord;
  rec: IwbMainRecord;
begin
  Result := nil;
  for i := 0 to FileCount - 1 do begin
    grp := GroupBySignature(FileByIndex(i), sig);
    if Assigned(grp) then begin
      rec := MainRecordByEditorID(grp, edid);
      if Assigned(rec) then begin
        Result := WinningOverride(rec);
        Exit;
      end;
    end;
  end;
end;

// Add a single LVLI entry referencing rec, with level=1, count=1
procedure AddLVLIEntry(listRec: IInterface; rec: IwbMainRecord);
var
  entries, entry: IInterface;
  srcFile: IwbFile;
begin
  // ensure masters exist for referenced record, but avoid adding self as master
  srcFile := GetFile(rec);
  if Assigned(srcFile) and (srcFile <> OutFile) then
    AddMasterIfMissing(OutFile, GetFileName(srcFile));

  entries := ElementByPath(listRec, 'Leveled List Entries');
  if not Assigned(entries) then
    entries := Add(listRec, 'Leveled List Entries', True);

  entry := ElementAssign(entries, HighInteger, nil, False);
  SetElementNativeValues(entry, 'LVLO\Level', 1);
  SetElementNativeValues(entry, 'LVLO\Count', 1);
  SetElementNativeValues(entry, 'LVLO\Reference', FormID(rec));
end;

// Create a LVLI with given EDID and fill from JSON array of weapon objects
procedure CreateLeveledList(edid: string; arr: TJsonArray);
var
  grp: IwbGroupRecord;
  listRec, entries: IInterface;
  i: Integer;
  itemObj: TJsonObject;
  rec: IwbMainRecord;
  sig, eid: string;
begin
  // Skip creating leveled list if array is empty
  if not Assigned(arr) or (arr.Count = 0) then begin
    AddMessage('Skipping empty list: ' + edid);
    Exit;
  end;

  grp := GroupBySignature(OutFile, 'LVLI');
  if not Assigned(grp) then
    grp := Add(OutFile, 'LVLI', True);
  listRec := Add(grp, 'LVLI', True);
  // Capitalize EDID and prefix with CLL_
  SetElementEditValues(listRec, 'EDID', 'CLL_' + UpperCase(edid));

  // Remove any auto-created empty entries
  entries := ElementByPath(listRec, 'Leveled List Entries');
  if Assigned(entries) then
    RemoveElement(listRec, 'Leveled List Entries');

  for i := 0 to arr.Count - 1 do begin
    itemObj := arr.O[i];
    sig := itemObj.S['record_type'];
    eid := itemObj.S['editor_id'];
    if (sig = '') then sig := 'WEAP';
    if (eid <> '') then begin
      rec := FindRecordByEDID(sig, eid);
      if Assigned(rec) then
        AddLVLIEntry(listRec, rec)
      else
        AddMessage('Missing record for EDID: ' + eid + ' (' + sig + ')');
    end;
  end;
end;

function Initialize: Integer;
var
  sPath: string;
begin
  if (wbGameMode <> gmFO4) and (wbGameMode <> gmFO4VR) then begin
    AddMessage('This script is for FO4/FO4VR only.');
    Result := 1;
    Exit;
  end;

  // Load JSON (try common locations)
  Json := TJsonObject.Create;
  try
    sPath := 'weapons.json';
    try
      Json.LoadFromFile(sPath, True);
    except
      // try relative to Edit Scripts folder
      sPath := 'Edit Scripts\weapons.json';
      try
        Json.LoadFromFile(sPath, True);
      except
        // as a last resort prompt for path
        if not InputQuery('JSON Path', 'Enter path to weapons.json', sPath) then begin
          AddMessage('No JSON path provided.');
          Result := 1;
          Exit;
        end;
        Json.LoadFromFile(sPath, True);
      end;
    end;
  finally
    // Json object will be freed in Finalize
  end;

  // Continue to Process() to pick target plugin from selection
  Result := 0;
end;

function Process(e: IInterface): integer;
begin
  // Use the currently selected plugin/file as the output
  if not Assigned(OutFile) then
    OutFile := GetFile(e);
  Result := 0;
end;

function Finalize: Integer;
var
  lore, nonlore, weaponType: TJsonObject;
  i, j: Integer;
  loreTypes, nonloreTypes, rarities: TStringList;
  typeName, rarity, listName: string;
begin
  if not Assigned(OutFile) then begin
    AddMessage('No target plugin selected. Select a record or the plugin, then re-run.');
    if Assigned(Json) then Json.Free;
    Result := 1;
    Exit;
  end;

  rarities := TStringList.Create;
  rarities.Add('common');
  rarities.Add('uncommon');
  rarities.Add('rare');

  try
    // Build leveled lists from JSON into the selected plugin
    lore := Json.O['lore_friendly'];
    nonlore := Json.O['non_lore_friendly'];

    if Assigned(lore) then begin
      loreTypes := TStringList.Create;
      try
        // Get all weapon type keys
        for i := 0 to lore.Count - 1 do
          loreTypes.Add(lore.Names[i]);

        // For each weapon type, create lists for each rarity
        for i := 0 to loreTypes.Count - 1 do begin
          typeName := loreTypes[i];
          weaponType := lore.O[typeName];
          if Assigned(weaponType) then begin
            for j := 0 to rarities.Count - 1 do begin
              rarity := rarities[j];
              if weaponType.Contains(rarity) then begin
                listName := 'lorefriendly_' + StringReplace(typeName, ' ', '', [rfReplaceAll]) + '_' + rarity;
                CreateLeveledList(listName, weaponType.A[rarity]);
              end;
            end;
          end;
        end;
      finally
        loreTypes.Free;
      end;
    end else
      AddMessage('Missing "lore_friendly" section in JSON.');

    if Assigned(nonlore) then begin
      nonloreTypes := TStringList.Create;
      try
        // Get all weapon type keys
        for i := 0 to nonlore.Count - 1 do
          nonloreTypes.Add(nonlore.Names[i]);

        // For each weapon type, create lists for each rarity
        for i := 0 to nonloreTypes.Count - 1 do begin
          typeName := nonloreTypes[i];
          weaponType := nonlore.O[typeName];
          if Assigned(weaponType) then begin
            for j := 0 to rarities.Count - 1 do begin
              rarity := rarities[j];
              if weaponType.Contains(rarity) then begin
                listName := 'nonlorefriendly_' + StringReplace(typeName, ' ', '', [rfReplaceAll]) + '_' + rarity;
                CreateLeveledList(listName, weaponType.A[rarity]);
              end;
            end;
          end;
        end;
      finally
        nonloreTypes.Free;
      end;
    end else
      AddMessage('Missing "non_lore_friendly" section in JSON.');

    AddMessage('Leveled lists created in selected plugin: ' + GetFileName(OutFile));
  finally
    rarities.Free;
  end;

  if Assigned(Json) then Json.Free;
  Result := 0;
end;

end.
