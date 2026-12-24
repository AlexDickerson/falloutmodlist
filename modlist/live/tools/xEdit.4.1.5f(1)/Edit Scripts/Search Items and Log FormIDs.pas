{
  Search items from file and log FormIDs to message box
  Reads itemsToSearch.txt and finds FormIDs for each item name
}
unit SearchItemsAndLogFormIDs;

var
  sl: TStringList;
  i, j, k, m: integer;
  itemName: string;
  rec: IInterface;
  msg: string;
  f: IwbFile;
  grp: IInterface;
  fullValue: string;
  found: boolean;
  signatures: TStringList;

// Initialize - load items from file
function Initialize: integer;
begin
  Result := 0;
  sl := TStringList.Create;
  sl.LoadFromFile(ScriptsPath + 'itemsToSearch.txt');
  msg := 'FormIDs Found:' + #13#10 + #13#10;
end;

// Main processing
function Process(e: IInterface): integer;
begin
  Result := 0;
end;

// Finalize - search for items and log results
function Finalize: integer;
begin
  AddMessage('========== FormIDs Found ==========');
  
  // Setup list of record types to search
  signatures := TStringList.Create;
  signatures.Add('ARMO');
  signatures.Add('CLTH');
  signatures.Add('WEAP');
  signatures.Add('AMMO');
  
  // For each item in the list
  for i := 0 to sl.Count - 1 do begin
    itemName := Trim(sl[i]);
    if itemName = '' then Continue;
    
    found := False;
    
    // Search through all files
    for j := 0 to FileCount - 1 do begin
      f := FileByIndex(j);
      
      // Search in each record type
      for k := 0 to signatures.Count - 1 do begin
        grp := GroupBySignature(f, signatures[k]);
        if Assigned(grp) then begin
          // Search through all records in this group
          for m := 0 to ElementCount(grp) - 1 do begin
            rec := ElementByIndex(grp, m);
            fullValue := GetElementEditValues(rec, 'FULL');
            
            if Pos(LowerCase(itemName), LowerCase(fullValue)) > 0 then begin
              AddMessage(itemName + ': ' + IntToHex(GetLoadOrderFormID(rec), 8) + ' (' + GetFileName(f) + ')');
              found := True;
              Break;
            end;
          end;
          if found then Break;
        end;
      end;
      if found then Break;
    end;
    
    if not found then begin
      AddMessage(itemName + ': NOT FOUND');
    end;
  end;
  
  AddMessage('==================================');
  signatures.Free;
  sl.Free;
  Result := 0;
end;

end.
