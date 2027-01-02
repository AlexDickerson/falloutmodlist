unit CheckErrors;
// Every error xEdit sees in the plugins named in targets.txt. Changes nothing.
var errs, report, targets: TStringList; links: integer;

function Local(r: IInterface): string;
begin
  Result := GetFileName(GetFile(MasterOrSelf(r))) + ':' + IntToHex(FormID(r) and $00FFFFFF, 6);
end;

procedure Walk(e: IInterface; path, rec: string);
var i: integer; s: string;
begin
  s := Check(e);
  if s <> '' then errs.Add(rec + '|' + path + '|' + s);
  if ElementCount(e) > 0 then begin
    for i := 0 to ElementCount(e) - 1 do
      Walk(ElementByIndex(e, i), path + '\' + Name(ElementByIndex(e, i)), rec);
  end
  else if Assigned(LinksTo(e)) then Inc(links);
end;

procedure CheckFile(name: string);
var f, r: IInterface; i, j, n: integer;
begin
  f := nil; n := errs.Count; links := 0;
  for i := 0 to FileCount - 1 do
    if SameText(GetFileName(FileByIndex(i)), name) then f := FileByIndex(i);
  if not Assigned(f) then raise Exception.Create('missing file ' + name);
  for j := 0 to RecordCount(f) - 1 do begin
    r := RecordByIndex(f, j);
    for i := 0 to ElementCount(r) - 1 do
      Walk(ElementByIndex(r, i), '\' + Name(ElementByIndex(r, i)),
        name + '|' + Signature(r) + ' ' + Local(r) + ' ' + EditorID(r));
  end;
  report.Add(name + ' records ' + IntToStr(RecordCount(f)) + ' links ' + IntToStr(links) + ' errors ' + IntToStr(errs.Count - n));
end;

function Initialize: integer;
var i: integer;
begin
  Result := 1;
  errs := TStringList.Create; report := TStringList.Create; targets := TStringList.Create;
  try
    targets.LoadFromFile(ScriptsPath + 'targets.txt');
    for i := 0 to targets.Count - 1 do CheckFile(targets[i]);
    errs.SaveToFile(ScriptsPath + 'errors.txt');
    report.Add('errors ' + IntToStr(errs.Count));
    report.Add('RESULT: OK');
  except
    on E: Exception do report.Add('FAIL: ' + E.Message);
  end;
  report.Add('DONE');
  report.SaveToFile(ScriptsPath + 'report.txt');
end;

end.
