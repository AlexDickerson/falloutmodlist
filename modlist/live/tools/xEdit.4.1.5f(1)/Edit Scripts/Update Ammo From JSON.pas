{
  Update AMMO records from ammo.json
  
  Reads ammo.json and updates damage/weight/name on AMMO records by formID.
  The selected plugin (first selected record/file) is used as the target for overrides.
}
unit UpdateAmmoFromJSON;

var
  Json: TJsonObject;
  TargetFile: IwbFile;
  UpdatedCount: Integer;
  MissingCount: Integer;
  jsonPath: string;

// Return override of e in the given file, or the element itself if already there
function GetOverrideInFile(e: IInterface; f: IwbFile): IInterface;
var
  i: Integer;
  o: IInterface;
begin
  Result := nil;
  if (not Assigned(e)) or (not Assigned(f)) then
    Exit;

  if Equals(GetFile(e), f) then begin
    Result := e;
    Exit;
  end;

  for i := 0 to OverrideCount(e) - 1 do begin
    o := OverrideByIndex(e, i);
    if Assigned(o) and Equals(GetFile(o), f) then begin
      Result := o;
      Exit;
    end;
  end;
end;

// Find AMMO record by name (FULL field) across all loaded files
function FindAmmoByName(ammoName: string): IInterface;
var
  i, j: Integer;
  f: IwbFile;
  grp: IwbGroupRecord;
  rec: IInterface;
  fullElement: IInterface;
  fullValue: string;
begin
  Result := nil;
  
  // Search through all files
  for i := 0 to FileCount - 1 do begin
    f := FileByIndex(i);
    grp := GroupBySignature(f, 'AMMO');
    
    if Assigned(grp) then begin
      // Search through all AMMO records in this file
      for j := 0 to ElementCount(grp) - 1 do begin
        rec := ElementByIndex(grp, j);
        if Assigned(rec) then begin
          fullElement := ElementByPath(rec, 'FULL');
          if Assigned(fullElement) then begin
            fullValue := GetEditValue(fullElement);
            if SameText(fullValue, ammoName) then begin
              Result := WinningOverride(rec);
              Exit;
            end;
          end;
        end;
      end;
    end;
  end;
end;

// Update a single AMMO entry from JSON object
procedure UpdateAmmoEntry(obj: TJsonObject);
var
  rec: IInterface;
  tgtRec: IInterface;
  name: string;
  dmg: Integer;
  wt: Double;
begin
  name := Trim(obj.S['name']);
  if name = '' then begin
    AddMessage('Skipping entry missing name');
    Exit;
  end;

  rec := FindAmmoByName(name);
  if not Assigned(rec) then begin
    AddMessage('AMMO not found: ' + name);
    Inc(MissingCount);
    Exit;
  end;

  // Decide target file from user selection if not already set
  if not Assigned(TargetFile) then
    TargetFile := GetFile(rec);

  // Only update if the record already exists in the target file (no new masters)
  tgtRec := GetOverrideInFile(rec, TargetFile);
  if not Assigned(tgtRec) then begin
    AddMessage('Skipping ' + name + ' - no override in target file and adding masters is disabled');
    Exit;
  end;

  if obj.Types['damage'] <> jdtNone then begin
    dmg := obj.I['damage'];
    SetElementNativeValues(tgtRec, 'DNAM\Damage', dmg);
  end;

  if obj.Types['weight'] <> jdtNone then begin
    wt := obj.F['weight'];
    SetElementNativeValues(tgtRec, 'DATA\Weight', wt);
  end;

  Inc(UpdatedCount);
  AddMessage('Updated: ' + name);
end;

function Initialize: Integer;
begin
  Result := 0;
  UpdatedCount := 0;
  MissingCount := 0;
  jsonPath := 'ammo.json';

  Json := TJsonObject.Create;
  try
    try
      Json.LoadFromFile(jsonPath, True);
    except
      // Try relative to Edit Scripts
      jsonPath := ScriptsPath + 'ammo.json';
      try
        Json.LoadFromFile(jsonPath, True);
      except
        if not InputQuery('JSON Path', 'Enter path to ammo.json', jsonPath) then begin
          AddMessage('No JSON path provided.');
          Result := 1;
          Exit;
        end;
        Json.LoadFromFile(jsonPath, True);
      end;
    end;
  except
    AddMessage('Failed to load JSON: ' + jsonPath);
    Json.Free;
    Result := 1;
    Exit;
  end;

  AddMessage('============================================');
  AddMessage('Updating AMMO records from JSON');
  AddMessage('JSON: ' + jsonPath);
  AddMessage('Select a plugin/record to choose target file.');
  AddMessage('============================================');
  AddMessage('');
end;

function Process(e: IInterface): integer;
begin
  // Remember the first selected file as target
  if not Assigned(TargetFile) then
    TargetFile := GetFile(e);
  Result := 0;
end;

function Finalize: Integer;
var
  i, j: Integer;
  key: string;
  arr: TJsonArray;
  obj: TJsonObject;
begin
  Result := 0;

  if not Assigned(TargetFile) then begin
    AddMessage('No target plugin selected. Select a record or plugin then re-run.');
    Json.Free;
    Result := 1;
    Exit;
  end;

  // Iterate all arrays at the root of JSON
  for i := 0 to Json.Count - 1 do begin
    key := Json.Names[i];
    if Json.Types[key] = jdtArray then begin
      arr := Json.A[key];
      for j := 0 to arr.Count - 1 do begin
        obj := arr.O[j];
        UpdateAmmoEntry(obj);
      end;
    end;
  end;

  AddMessage('');
  AddMessage('============================================');
  AddMessage('Done');
  AddMessage('Updated: ' + IntToStr(UpdatedCount));
  AddMessage('Missing: ' + IntToStr(MissingCount));
  AddMessage('Target file: ' + GetFileName(TargetFile));
  AddMessage('============================================');

  Json.Free;
end;

end.
