{
  Inject custom leveled lists into vanilla leveled lists based on leveled_list_mappings.json
  
  This script reads leveled_list_mappings.json and adds entries from custom leveled lists
  (e.g., CLL_LOREFRIENDLY_PISTOL_COMMON) into vanilla leveled lists (e.g., LLI_Raider_Weapons).
  
  Existing entries in vanilla lists are preserved.
}

unit UserScript;

var
  Json: TJsonObject;
  ProcessedLists: TStringList; // Track which vanilla lists we've modified

// Find a leveled list by editor ID
function FindLeveledListByEDID(edid: string): IwbMainRecord;
var
  i: Integer;
  grp: IwbGroupRecord;
  rec: IwbMainRecord;
begin
  Result := nil;
  for i := 0 to FileCount - 1 do begin
    grp := GroupBySignature(FileByIndex(i), 'LVLI');
    if Assigned(grp) then begin
      rec := MainRecordByEditorID(grp, edid);
      if Assigned(rec) then begin
        Result := WinningOverride(rec);
        Exit;
      end;
    end;
  end;
end;

// Count occurrences of a specific reference within a leveled list
function CountReferenceOccurrences(listRec: IInterface; targetFormID: Integer): Integer;
var
  entries, entry, ref: IInterface;
  i: Integer;
begin
  Result := 0;
  entries := ElementByPath(listRec, 'Leveled List Entries');
  if not Assigned(entries) then Exit;

  for i := 0 to ElementCount(entries) - 1 do begin
    entry := ElementByIndex(entries, i);
    ref := ElementByPath(entry, 'LVLO\Reference');
    if Assigned(ref) and (GetNativeValue(ref) = targetFormID) then
      Inc(Result);
  end;
end;

// Add a leveled list entry
procedure AddLVLIEntry(listRec: IInterface; customListRec: IwbMainRecord);
var
  entries, entry: IInterface;
  targetFile: IwbFile;
  srcFile: IwbFile;
begin
  // Get the file we're modifying (use the file of the override or the master)
  targetFile := GetFile(listRec);
  
  // Ensure masters exist for referenced record, avoid adding self as master
  srcFile := GetFile(customListRec);
  if Assigned(srcFile) and (srcFile <> targetFile) then
    AddMasterIfMissing(targetFile, GetFileName(srcFile));

  entries := ElementByPath(listRec, 'Leveled List Entries');
  if not Assigned(entries) then
    entries := Add(listRec, 'Leveled List Entries', True);

  entry := ElementAssign(entries, HighInteger, nil, False);
  SetElementNativeValues(entry, 'LVLO\Level', 1);
  SetElementNativeValues(entry, 'LVLO\Count', 1);
  SetElementNativeValues(entry, 'LVLO\Reference', Integer(FormID(customListRec)));
  
  AddMessage('  Added: ' + GetElementEditValues(customListRec, 'EDID'));
end;

// Process a single mapping entry
procedure ProcessMapping(mappingObj: TJsonObject);
var
  formID, editorID, description: string;
  vanillaList, customList: IwbMainRecord;
  mappedLists: TJsonArray;
  i, k, desiredCount, existingCount: Integer;
  customListEDID: string;
  vanillaOverride: IInterface;
  targetPlugin: IwbFile;
  freq: TStringList;
  key: string;
begin
  formID := mappingObj.S['form_id'];
  editorID := mappingObj.S['editor_id'];
  description := mappingObj.S['description'];
  mappedLists := mappingObj.A['mapped_lists'];
  
  if not Assigned(mappedLists) or (mappedLists.Count = 0) then begin
    AddMessage('Skipping ' + editorID + ' - no mapped lists');
    Exit;
  end;

  // Find the vanilla leveled list
  vanillaList := FindLeveledListByEDID(editorID);
  if not Assigned(vanillaList) then begin
    AddMessage('WARNING: Vanilla list not found: ' + editorID);
    Exit;
  end;
  
  AddMessage('Processing: ' + editorID + ' (' + description + ')');
  
  // Get or create override in the target plugin
  targetPlugin := GetFile(vanillaList);
  
  // If vanilla list is from a master, we need to create an override
  if GetIsESM(targetPlugin) then begin
    AddMessage('  Creating override for master record...');
    // The override will be created in whichever plugin is selected
    // We'll use the file from the first custom list we find
  end;
  
  vanillaOverride := vanillaList;
  
  // Build frequency map of desired duplicate entries from JSON
  freq := TStringList.Create;
  try
    // Keep unsorted to allow Values[] updates without EStringListError
    freq.Sorted := False;
    freq.Duplicates := dupIgnore;

    for i := 0 to mappedLists.Count - 1 do begin
      customListEDID := mappedLists.S[i];
      // increment desired count using IndexOfName/ValueFromIndex to avoid sorted list issues
      k := freq.IndexOfName(customListEDID);
      if k < 0 then
        freq.Add(customListEDID + '=1')
      else
        freq.ValueFromIndex[k] := IntToStr(StrToIntDef(freq.ValueFromIndex[k], 0) + 1);
    end;

    // For each unique EDID, add entries until desired count is met
    for i := 0 to freq.Count - 1 do begin
      key := freq.Names[i];
      desiredCount := StrToIntDef(freq.ValueFromIndex[i], 1);

      customList := FindLeveledListByEDID(key);
      if not Assigned(customList) then begin
        AddMessage('  WARNING: Custom list not found: ' + key);
        Continue;
      end;

      existingCount := CountReferenceOccurrences(vanillaOverride, Integer(FormID(customList)));
      if existingCount >= desiredCount then begin
        AddMessage('  Already at desired count for ' + key + ' (' + IntToStr(existingCount) + ')');
        Continue;
      end;

      for k := existingCount + 1 to desiredCount do
        AddLVLIEntry(vanillaOverride, customList);
    end;
  finally
    freq.Free;
  end;
  
  ProcessedLists.Add(editorID);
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

  ProcessedLists := TStringList.Create;
  ProcessedLists.Sorted := True;
  ProcessedLists.Duplicates := dupIgnore;

  // Load JSON
  Json := TJsonObject.Create;
  try
    sPath := 'leveled_list_mappings.json';
    try
      Json.LoadFromFile(sPath, True);
    except
      // try relative to Edit Scripts folder
      sPath := 'Edit Scripts\leveled_list_mappings.json';
      try
        Json.LoadFromFile(sPath, True);
      except
        // prompt for path
        if not InputQuery('JSON Path', 'Enter path to leveled_list_mappings.json', sPath) then begin
          AddMessage('No JSON path provided.');
          Result := 1;
          Exit;
        end;
        Json.LoadFromFile(sPath, True);
      end;
    end;
    AddMessage('Loaded mappings from: ' + sPath);
  except
    on E: Exception do begin
      AddMessage('Error loading JSON: ' + E.Message);
      if Assigned(Json) then Json.Free;
      Result := 1;
      Exit;
    end;
  end;

  Result := 0;
end;

function Process(e: IInterface): integer;
begin
  // We don't need per-record processing
  Result := 0;
end;

function Finalize: Integer;
var
  mappings: TJsonArray;
  i: Integer;
  mappingObj: TJsonObject;
begin
  if not Assigned(Json) then begin
    Result := 1;
    Exit;
  end;

  try
    mappings := Json.A['vanilla_to_custom_mappings'];
    if not Assigned(mappings) then begin
      AddMessage('ERROR: No vanilla_to_custom_mappings array found in JSON');
      Result := 1;
      Exit;
    end;

    AddMessage('');
    AddMessage('========================================');
    AddMessage('Processing ' + IntToStr(mappings.Count) + ' leveled list mappings...');
    AddMessage('========================================');
    AddMessage('');

    for i := 0 to mappings.Count - 1 do begin
      mappingObj := mappings.O[i];
      if Assigned(mappingObj) then
        ProcessMapping(mappingObj);
    end;

    AddMessage('');
    AddMessage('========================================');
    AddMessage('Injection complete!');
    AddMessage('Modified ' + IntToStr(ProcessedLists.Count) + ' vanilla leveled lists');
    AddMessage('========================================');
  finally
    if Assigned(Json) then Json.Free;
    if Assigned(ProcessedLists) then ProcessedLists.Free;
  end;

  Result := 0;
end;

end.
