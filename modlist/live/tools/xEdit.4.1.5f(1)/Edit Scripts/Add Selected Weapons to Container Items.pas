{
  Add Selected Weapons to Container Items

  Select one Container (CONT) record and one or more Weapon (WEAP) records.
  This script will add each selected WEAP into the container's Items list
  as CNTO entries with a configurable count (default 1).
}
unit AddSelectedWeaponsToContainerItems;

var
  containerRec: IInterface;
  weaponEdids: TStringList;
  weaponFiles: TStringList;
  addedCount: Integer;
  skippedCount: Integer;
  defaultCount: Integer;

function Initialize: integer;
begin
  Result := 0;
  containerRec := nil;
  weaponEdids := TStringList.Create;
  weaponEdids.Sorted := False;
  weaponEdids.Duplicates := dupIgnore;
  weaponFiles := TStringList.Create;
  weaponFiles.Sorted := False;
  weaponFiles.Duplicates := dupIgnore;
  addedCount := 0;
  skippedCount := 0;
  defaultCount := 1; // change if you want more than 1 item per entry
  AddMessage('=== Add Selected Weapons to Container Items ===');
end;

function FindContainerInSelection(e: IInterface): boolean;
begin
  Result := False;
  if Signature(e) = 'CONT' then begin
    if not Assigned(containerRec) then begin
      containerRec := e;
      AddMessage('Target Container: ' + Name(containerRec));
      Result := True;
    end else begin
      AddMessage('Warning: Multiple containers selected. Using first: ' + Name(containerRec));
    end;
  end;
end;

function Process(e: IInterface): integer;
var
  edid, fName: string;
begin
  Result := 0;

  // Capture the container (CONT) once
  if FindContainerInSelection(e) then Exit;

  // Collect selected WEAP records
  if Signature(e) = 'WEAP' then begin
    // If container is already selected, add immediately
    if Assigned(containerRec) then begin
      AddMessage('  DEBUG: Immediate add for selected WEAP: ' + Name(e));
      if AddWeaponToContainer(containerRec, e) then
        AddMessage('  Added: ' + Name(e))
      else
        AddMessage('  Skipped (exists): ' + Name(e));
    end else begin
      // Otherwise queue by EDID and source file name
      edid := EditorID(e);
      fName := GetFileName(GetFile(e));
      AddMessage('  DEBUG: Queuing WEAP by EDID: ' + edid + ' from ' + fName);
      weaponEdids.Add(edid);
      weaponFiles.Add(fName);
    end;
  end;
end;

function ContainerItemsPath(rec: IInterface): string;
begin
  // Standard path for container items list in xEdit
  Result := 'Items';
end;

function HasItem(container: IInterface; target: IInterface): boolean;
var
  items: IInterface;
  i: Integer;
  entry: IInterface;
  itemField: IInterface;
  linked: IInterface;
begin
  Result := False;
  items := ElementByPath(container, ContainerItemsPath(container));
  if not Assigned(items) then begin
    AddMessage('  DEBUG: Items list not found in container: ' + Name(container));
    Exit;
  end;

  AddMessage('  DEBUG: Scanning existing CNTO entries (count=' + IntToStr(ElementCount(items)) + ')');
  for i := 0 to ElementCount(items) - 1 do begin
    entry := ElementByIndex(items, i);
    itemField := ElementByPath(entry, 'CNTO - Item\Item');
    if not Assigned(itemField) then begin
      AddMessage('    DEBUG: Entry #' + IntToStr(i) + ' missing Item field');
      Continue;
    end;
    linked := LinksTo(itemField);
    if Assigned(linked) then begin
      AddMessage('    DEBUG: Entry #' + IntToStr(i) + ' links to ' + Name(linked));
      if FormID(linked) = FormID(target) then begin
        AddMessage('    DEBUG: Duplicate found for ' + Name(target));
        Result := True;
        Exit;
      end;
    end else
      AddMessage('    DEBUG: Entry #' + IntToStr(i) + ' Item is not linked');
  end;
end;

function AddWeaponToContainer(container: IInterface; weaponRec: IInterface): boolean;
var
  items: IInterface;
  newEntry: IInterface;
  itemField: IInterface;
begin
  Result := False;

  // Ensure Items list exists
  items := ElementByPath(container, ContainerItemsPath(container));
  if not Assigned(items) then begin
    AddMessage('  DEBUG: Items list missing. Creating...');
    items := Add(container, ContainerItemsPath(container), True);
  end else
    AddMessage('  DEBUG: Items list found with ' + IntToStr(ElementCount(items)) + ' entries');

  // Avoid duplicate entries
  if HasItem(container, weaponRec) then begin
    AddMessage('  DEBUG: Weapon already present in container: ' + Name(weaponRec));
    Inc(skippedCount);
    Exit;
  end;

  // Create CNTO entry and set Item + Count
  AddMessage('  DEBUG: Creating CNTO entry for ' + Name(weaponRec));
  newEntry := Add(items, 'CNTO - Item', True);
  if not Assigned(newEntry) then begin
    AddMessage('  ERROR: Could not create CNTO entry');
    Exit;
  end;

  // Get the Item field and assign the weapon record directly
  itemField := ElementByPath(newEntry, 'CNTO - Item\Item');
  if not Assigned(itemField) then begin
    AddMessage('  ERROR: Could not get Item field from CNTO entry');
    Exit;
  end;

  // Directly assign the record reference using ElementAssign
  AddMessage('  DEBUG: Linking Item -> ' + Name(weaponRec));
  ElementAssign(itemField, LowInteger, weaponRec, False);

  // Set count
  AddMessage('  DEBUG: Setting Count -> ' + IntToStr(defaultCount));
  SetEditValue(ElementByPath(newEntry, 'CNTO - Item\Count'), IntToStr(defaultCount));

  Inc(addedCount);
  AddMessage('  DEBUG: CNTO created successfully. Total added so far: ' + IntToStr(addedCount));
  Result := True;
end;

procedure DumpContainerItems(container: IInterface);
var
  items, entry, itemField: IInterface;
  i: Integer;
  linked: IInterface;
  countVal: string;
begin
  AddMessage('--- DEBUG: Container Items Dump: ' + Name(container));
  items := ElementByPath(container, ContainerItemsPath(container));
  if not Assigned(items) then begin
    AddMessage('  DEBUG: Items list missing');
    Exit;
  end;
  AddMessage('  DEBUG: Items count = ' + IntToStr(ElementCount(items)));
  for i := 0 to ElementCount(items) - 1 do begin
    entry := ElementByIndex(items, i);
    itemField := ElementByPath(entry, 'CNTO - Item\Item');
    if Assigned(itemField) then begin
      linked := LinksTo(itemField);
      if Assigned(linked) then
        AddMessage('    DEBUG: [' + IntToStr(i) + '] Item -> ' + Name(linked))
      else
        AddMessage('    DEBUG: [' + IntToStr(i) + '] Item not linked');
    end else
      AddMessage('    DEBUG: [' + IntToStr(i) + '] CNTO entry missing Item field');

    countVal := GetEditValue(ElementByPath(entry, 'CNTO - Item\Count'));
    if countVal = '' then countVal := '(empty)';
    AddMessage('    DEBUG: [' + IntToStr(i) + '] Count = ' + countVal);
  end;
  AddMessage('--- DEBUG: End Dump');
end;

function Finalize: integer;
var
  i: Integer;
  wRec: IInterface;
  srcFile: IwbFile;
  fObj: IwbFile;
  edid, fName: string;
begin
  Result := 0;

  if not Assigned(containerRec) then begin
    AddMessage('ERROR: Please select one Container (CONT) record along with WEAP records.');
    Exit;
  end;

  if (weaponEdids.Count = 0) and (skippedCount = 0) and (addedCount = 0) then begin
    AddMessage('ERROR: No WEAP records selected.');
    Exit;
  end;

  srcFile := GetFile(containerRec);
  AddMessage('Adding queued weapons to container: ' + Name(containerRec));
  DumpContainerItems(containerRec);

  // Resolve queued weapons (for cases where container was selected after WEAPs)
  for i := 0 to weaponEdids.Count - 1 do begin
    edid := weaponEdids[i];
    fName := weaponFiles[i];
    fObj := FileByName(fName);
    if not Assigned(fObj) then begin
      AddMessage('  WARN: Could not open source file: ' + fName);
      Continue;
    end;
    wRec := MainRecordByEditorID(fObj, edid);
    if not Assigned(wRec) then begin
      AddMessage('  WARN: Could not resolve weapon by EDID: ' + edid + ' in ' + fName);
      Continue;
    end;

    if Signature(wRec) <> 'WEAP' then begin
      AddMessage('  WARN: Resolved record is not WEAP: ' + Name(wRec));
      Continue;
    end;

    if AddWeaponToContainer(containerRec, wRec) then
      AddMessage('  Added: ' + Name(wRec))
    else
      AddMessage('  Skipped (exists): ' + Name(wRec));
  end;

  AddMessage('');
  DumpContainerItems(containerRec);
  AddMessage('Done. Added: ' + IntToStr(addedCount) + ' | Skipped: ' + IntToStr(skippedCount));
  weaponEdids.Free;
  weaponFiles.Free;
end;

end.
