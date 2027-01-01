{ Split a verified two-set room in a disposable Data folder. See README for input copies.
  IDs are local to each file. Resolve new master indices before replacing links. }
unit SplitAnimations;
uses ClaudeMasters;
var report:TStringList;
    core,adapter,room,arms:IInterface;
procedure Require(ok:boolean; msg:string);
begin
  if not ok then raise Exception.Create(msg);
end;

procedure SavePlugin(f:IInterface);
var s:TFileStream;
begin
  CheckMasters(f);
  s:=TFileStream.Create(ScriptsPath+GetFileName(f),fmCreate);
  try
    FileWriteToStream(f,s,False);
  finally
    s.Free;
  end;
end;

procedure Redirect(f:IInterface; sig,field:string);
var g,r,t,v:IInterface;
    i,j,n,id:integer;
begin
  AllowMastersOf(f);
  AllowMaster(GetFileName(core));
  SafeAddMasters(ElementByIndex(GroupBySignature(core,'RACE'),0),f,False);
  j:=-1;
  for i:=0 to Pred(MasterCount(f)) do
    if SameText(GetFileName(MasterByIndex(f,i)),GetFileName(core)) then j:=i;
  Require(j>=0,'missing core');
  g:=GroupBySignature(f,sig);
  n:=0;
  for i:=0 to Pred(ElementCount(g)) do begin
    r:=ElementByIndex(g,i);
    v:=ElementBySignature(r,field);
    id:=GetNativeValue(v) and $FFFFFF;
    if id=$13746 then Continue;
    Require((id=$8AA) or (id=$8AB) or (id=$8B0) or (id=$8B1),'unexpected race');
    SetNativeValue(v,j*$1000000+id);
    t:=LinksTo(v);
    Require(SameText(GetFileName(GetFile(t)),GetFileName(core)),'wrong owner');
    report.Add(EditorID(r)+' -> '+EditorID(t));
    Inc(n);
  end;
  if sig='NPC_' then Require(n=8,'subjects') else Require(n=2,'gun graph count');
end;

procedure Build;
var i,id:integer; f,g,r:IInterface; s:string;
begin
  for i:=0 to Pred(FileCount) do begin
    f:=FileByIndex(i);
    s:=GetFileName(f);
    if SameText(s,'IronManEnemyAnimations.esp') then core:=f;
    if SameText(s,'IronManEnemyAnimGuns.esp') then adapter:=f;
    if SameText(s,'IronManAnimRoom.esp') then room:=f;
    if SameText(s,'IronManAnimWeapons.esp') then arms:=f;
  end;
  AllowMaster('Fallout4.esm');
  { Keep only the graph pairs in the core copy. Element zero is TES4. }
  for i:=Pred(ElementCount(core)) downto 1 do begin
    g:=ElementByIndex(core,i);
    if Pos('RACE',Name(g))=0 then Remove(g);
  end;
  g:=GroupBySignature(core,'RACE');
  Require(ElementCount(g)=4,'base graph count');
  for i:=0 to 3 do begin
    r:=ElementByIndex(g,i);
    id:=FixedFormID(r) and $FFFFFF;
    if id<$8B0 then s:='ADSH' else s:='JunePlayer';
    if id mod 2=1 then s:=s+'Graph';
    SetElementEditValues(r,'EDID','IMEnemy'+s);
    SetElementEditValues(r,'FULL','Human');
  end;
  { Rewire the consumers before removing their old record groups. }
  SavePlugin(core);
  Redirect(adapter,'RACE','SADD');
  Remove(GroupBySignature(adapter,'WEAP'));
  CleanMasters(adapter);
  SavePlugin(adapter);
  Redirect(room,'NPC_','RNAM');
  Remove(GroupBySignature(room,'RACE'));
  SavePlugin(room);
  Remove(GroupBySignature(arms,'RACE'));
  CleanMasters(arms);
  SavePlugin(arms);
  report.Add('RESULT: OK');
end;

function Initialize:integer;
begin
  Result:=1;
  report:=TStringList.Create;
  try
    Build;
  except
    on E:Exception do report.Add('FAIL: '+E.Message);
  end;
  if Assigned(core) then DiscardFile(core);
  if Assigned(adapter) then DiscardFile(adapter);
  if Assigned(room) then DiscardFile(room);
  if Assigned(arms) then DiscardFile(arms);
  report.Add('DONE');
  report.SaveToFile(ScriptsPath+'split.txt');
  report.Free;
end;
end.
