unit WornNightVision;

// FO4Edit. Use a fresh COPY of the existing override-only light plugin.
// Any error means discard the copy without saving. Never compact or renumber.
var
  patch, west, switch, playerRef: IInterface;

procedure Require(ok: Boolean; reason: string);
begin
  if not ok then raise Exception.Create(reason);
end;

function FindLocal(f: IInterface; sig, owner: string; id: Integer): IInterface;
var
  g, r, base: IInterface;
  i: Integer;
begin
  Result := nil;
  g := GroupBySignature(f, sig);
  for i := 0 to ElementCount(g) - 1 do begin
    r := ElementByIndex(g, i);
    base := MasterOrSelf(r);
    if SameText(GetFileName(GetFile(base)), owner) and
       ((FixedFormID(base) and $FFFFFF) = id) then begin
      Result := r;
      Exit;
    end;
  end;
  Require(False, 'Missing ' + owner + ' ' + sig + ' ' + IntToHex(id, 6));
end;

procedure AppendCheck(effect: IInterface; fn, kind, value: Integer; target: IInterface);
var
  list, c, arg: IInterface;
  n: Integer;
begin
  list := ElementByPath(effect, 'Conditions');
  n := 0;
  if Assigned(list) then n := ElementCount(list)
  else list := Add(effect, 'Conditions', True);
  if ElementCount(list) = n then ElementAssign(list, HighInteger, nil, False);
  Require(ElementCount(list) = n + 1, 'Cannot append condition');
  c := ElementByPath(ElementByIndex(list, n), 'CTDA');
  SetElementNativeValues(c, 'Type', kind);
  SetElementNativeValues(c, 'Comparison Value', value);
  SetElementNativeValues(c, 'Function', fn);
  SetElementNativeValues(c, 'Run On', 0);
  arg := ElementByIndex(c, 5); // FO4 CTDA parameter #1
  SetNativeValue(arg, LoadOrderFormIDtoFileFormID(patch, GetLoadOrderFormID(target)));
  Require(GetLoadOrderFormID(LinksTo(arg)) = GetLoadOrderFormID(target), 'Parameter mismatch');
  Require((GetElementNativeValues(c, 'Type') = kind) and
          (GetElementNativeValues(c, 'Function') = fn) and
          (GetElementNativeValues(c, 'Comparison Value') = value), 'Condition mismatch');
end;

procedure Gate(id: Integer; riot: Boolean);
var
  r, effects, effect, mgef, list: IInterface;
  i, hits: Integer;
begin
  if riot then
    r := FindLocal(patch, 'ENCH', 'BPDRiot.esp', id)
  else begin
    r := FindLocal(west, 'SPEL', 'WestTekTacticalOptics.esp', id);
    Require(IsWinningOverride(r), 'Review conflicting West Tek spell before building');
    AddRequiredElementMasters(r, patch, False);
    r := wbCopyElementToFile(r, patch, False, True);
  end;
  Require(Assigned(r) and IsWinningOverride(r), 'Expected winning override');
  effects := ElementByPath(r, 'Effects');
  hits := 0;
  for i := 0 to ElementCount(effects) - 1 do begin
    effect := ElementByIndex(effects, i);
    mgef := MasterOrSelf(LinksTo(ElementByPath(effect, 'EFID')));
    if riot then begin
      if not SameText(GetFileName(GetFile(mgef)), 'BPDRiot.esp') then Continue;
      if (FixedFormID(mgef) and $FFFFFF) <> $ABB then Continue;
    end else begin
      // Only the scripted filter. Leave stat bonuses and other effects alone.
      if not ElementExists(WinningOverride(mgef), 'VMAD') then Continue;
    end;
    Inc(hits);
    list := ElementByPath(effect, 'Conditions');
    if Assigned(list) then
      if ElementCount(list) > 0 then
        Require((GetElementNativeValues(ElementByIndex(list, ElementCount(list)-1),
          'CTDA\Type') and 1) = 0, 'Trailing OR on ' + Name(r));
    // Preserve previous conditions. Non-player subjects bypass only the new gate.
    if not riot then AppendCheck(effect, 136, 1, 0, playerRef);
    AppendCheck(effect, 74, 0, 1, switch);
    AddMessage('Gated ' + Name(r) + ' / ' + Name(mgef));
  end;
  Require(hits = 1, 'Expected one filter on ' + Name(r) + '. Discard copy and inspect.');
end;

function Initialize: Integer;
begin
  Result := 1;
  patch := FileByName('IronManRiotVision.esp');
  west := FileByName('WestTekTacticalOptics.esp');
  Require(Assigned(patch) and Assigned(west), 'Missing input files');
  Require(GetLoadOrder(west) < GetLoadOrder(patch), 'Load West Tek before patch');
  Require(not Assigned(GroupBySignature(patch, 'GLOB')), 'Start with original patch');
  playerRef := RecordByFormID(FileByName('Fallout4.esm'), $14, True);
  Require(Assigned(playerRef), 'Missing player reference');
  AddMasterIfMissing(patch, 'WestTekTacticalOptics.esp');
  switch := Add(patch, 'GLOB', True);
  Require((GetLoadOrderFormID(switch) and $FFF) = $800, 'Expected free local ID 800');
  SetElementEditValues(switch, 'EDID', 'IMWornNightVision');
  SetElementNativeValues(switch, 'FLTV', 1);
  Require(GetElementNativeValues(switch, 'FLTV') = 1, 'Expected initial value 1');
  Gate($ABE, True);
  Gate($AB3, True);
  Gate($8E6, False);
  Gate($84B, False);
  Gate($84C, False);
  AddMessage('Five gates built. Check errors and compare overrides before saving only the copy.');
  Result := 0;
end;

end.
