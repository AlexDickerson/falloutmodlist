{
  Claude Remove Deleted Mods: removes the nine Nexus-deleted mods from a COPY of WeaponBalance.esp.
  Runs only against the sandbox Data folder "Claude Output\cull\Data" and writes
  "Claude Output\cull\result-nine\WeaponBalance.esp". It refuses to run on any other Data folder.
  - cDrop:   whole plugin leaves the list: its records, list entries and master entry go
  - cUnlist: the mod stays; only this gun leaves the CLL_ lists (its balance record stays)
  - blank leveled list entries are only counted, and kept
}
unit ClaudeCull;

const
  cTarget = 'WeaponBalance.esp';

var
  Report, Drop, Unlist: TStringList;
  nRec, nEntry, nBlank, nItem: integer;

procedure Say(s: string);
begin
  AddMessage('CLAUDE: ' + s);
  Report.Add(s);
end;

function OwnerName(rec: IInterface): string;
begin
  Result := LowerCase(GetFileName(GetFile(MasterOrSelf(rec))));
end;

function IsDropped(rec: IInterface): boolean;
begin
  Result := Drop.IndexOf(OwnerName(rec)) >= 0;
end;

function IsUnlisted(rec: IInterface): boolean;
begin
  Result := Unlist.IndexOf(OwnerName(rec) + '|' + LowerCase(EditorID(rec))) >= 0;
end;

procedure CleanLists(f: IInterface);
var
  g, rec, entries, entry, tgt: IInterface;
  i, j: integer;
  why: string;
begin
  g := GroupBySignature(f, 'LVLI');
  for i := 0 to Pred(ElementCount(g)) do begin
    rec := ElementByIndex(g, i);
    entries := ElementByPath(rec, 'Leveled List Entries');
    if not Assigned(entries) then Continue;
    for j := Pred(ElementCount(entries)) downto 0 do begin
      entry := ElementByIndex(entries, j);
      why := '';
      if GetElementNativeValues(entry, 'LVLO\Item') = 0 then begin
        // kept on purpose
        Inc(nBlank);
      end else begin
        tgt := LinksTo(ElementByPath(entry, 'LVLO\Item'));
        if not Assigned(tgt) then
          Say('WARN unresolved entry in ' + EditorID(rec))
        else if IsDropped(tgt) or IsUnlisted(tgt) then begin
          why := EditorID(tgt);
          Inc(nEntry);
        end;
      end;
      if why <> '' then begin
        if why <> 'blank' then Say('LIST ' + EditorID(rec) + ' -' + why);
        RemoveByIndex(entries, j, True);
      end;
    end;
    if ElementCount(entries) = 0 then Say('WARN now empty: ' + EditorID(rec));
  end;
end;

procedure CleanContainers(f: IInterface);
var
  g, rec, items, tgt: IInterface;
  i, j: integer;
begin
  g := GroupBySignature(f, 'CONT');
  for i := 0 to Pred(ElementCount(g)) do begin
    rec := ElementByIndex(g, i);
    items := ElementByPath(rec, 'Items');
    if not Assigned(items) then Continue;
    for j := Pred(ElementCount(items)) downto 0 do begin
      tgt := LinksTo(ElementByPath(ElementByIndex(items, j), 'CNTO\Item'));
      if Assigned(tgt) then
        if IsDropped(tgt) then begin
          RemoveByIndex(items, j, True);
          Inc(nItem);
        end;
    end;
  end;
end;

procedure RemoveRecords(f: IInterface);
var
  i: integer;
  rec: IInterface;
begin
  for i := Pred(RecordCount(f)) downto 0 do begin
    rec := RecordByIndex(f, i);
    if Signature(rec) = 'TES4' then Continue;
    if IsDropped(rec) then begin
      Say('RECORD ' + Signature(rec) + ' ' + EditorID(rec) + ' of ' + OwnerName(rec));
      Remove(rec);
      Inc(nRec);
    end;
  end;
end;

procedure DoCull;
var
  f: IInterface;
  fs: TFileStream;
  i: integer;
begin
  Say('Data path: ' + wbDataPath);
  if Pos('claude output\cull\data', LowerCase(wbDataPath)) = 0 then begin
    Say('FAIL: not the sandbox Data folder');
    Exit;
  end;
  Say('Files loaded: ' + IntToStr(FileCount));
  for i := 0 to Pred(FileCount) do
    if SameText(GetFileName(FileByIndex(i)), cTarget) then f := FileByIndex(i);
  if not Assigned(f) then begin Say('FAIL: target not loaded'); Exit; end;
  Say('Before: records ' + IntToStr(RecordCount(f)) + ', masters ' + IntToStr(MasterCount(f)));

  CleanLists(f);
  CleanContainers(f);
  RemoveRecords(f);
  CleanMasters(f);

  Say('Removed: records ' + IntToStr(nRec) + ', list entries ' + IntToStr(nEntry)
    + ', blanks kept ' + IntToStr(nBlank) + ', container items ' + IntToStr(nItem));
  Say('After: records ' + IntToStr(RecordCount(f)) + ', masters ' + IntToStr(MasterCount(f)));
  for i := 0 to Pred(MasterCount(f)) do
    if Drop.IndexOf(LowerCase(GetFileName(MasterByIndex(f, i)))) >= 0 then
      Say('WARN still a master: ' + GetFileName(MasterByIndex(f, i)));

  for i := 0 to Pred(ElementCount(f)) do
    SetElementState(ElementByIndex(f, i), esModified);
  fs := TFileStream.Create(wbScriptsPath + 'Claude Output\cull\result-nine\' + cTarget, fmCreate);
  try
    FileWriteToStream(f, fs, 0);
  finally
    fs.Free;
  end;
  Say('RESULT: OK');
end;

procedure Setup;
begin
  Drop := TStringList.Create;
  Drop.Add('vd_sigmcxvirtus.esp');
  Drop.Add('vd_czscorpionevo.esp');
  Drop.Add('vd_gerbermelee.esp');
  Drop.Add('vd_sigmcxshrike.esp');
  Drop.Add('dv_cz_micro.esp');
  Drop.Add('vallas_barrett_m82a1.esp');
  Drop.Add('vallas_sig_mcx_redux.esp');
  Drop.Add('vallas_sig_mcx_redux_addon_pack.esp');
  Drop.Add('vallas_sig_mcx_redux_rattler_addon_pack.esp');
  Drop.Add('vallas_hk_mp7.esp');
  Unlist := TStringList.Create;
end;

function Initialize: integer;
begin
  Report := TStringList.Create;
  Setup;
  try
    DoCull;
  except
    on E: Exception do Say('FAIL: ' + E.Message);
  end;
  Say('DONE');
  Report.SaveToFile(wbScriptsPath + 'Claude Output\cull\report-nine.txt');
  Report.Free;
  Drop.Free;
  Unlist.Free;
  Result := 1;
end;

end.
