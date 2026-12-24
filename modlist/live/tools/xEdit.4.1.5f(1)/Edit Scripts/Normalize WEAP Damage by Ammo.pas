{
  Set AMMO Damage Values
  
  Sets ammunition damage values based on FormID mappings.
  This directly modifies the damage value on ammo records.
  
  Fill in the AmmoDamageMap below with FormID -> Damage mappings.
}
unit NormalizeAmmoDamage;

var
  AmmoDamageMap: TStringList;
  UpdatedCount: integer;

//===========================================================================
// Initialize the ammo to damage mapping
// Fill in your ammo FormIDs and desired damage values below
procedure InitializeAmmoDamageMap;
begin
  AmmoDamageMap := TStringList.Create;
  AmmoDamageMap.Duplicates := dupIgnore;
  
  // Format: AmmoDamageMap.Values['AmmoFormID'] := 'DamageValue';
  // Example: AmmoDamageMap.Values['0001F278'] := '10';  // .38 Round
  
  // === Fill in your ammo FormID to damage mappings below ===
  
  // === VANILLA FALLOUT 4 AMMO ===
  
  // Plasma Cartridge
  AmmoDamageMap.Values['0001DBB7'] := '60';
  
  // 10mm Round
  AmmoDamageMap.Values['0001F276'] := '20';
  
  // 5.56 Round
  AmmoDamageMap.Values['0001F278'] := '30';
  
  // .50 Caliber
  AmmoDamageMap.Values['0001F279'] := '140';
  
  // .45 Round
  AmmoDamageMap.Values['0001F66A'] := '20';
  
  // .308 Round
  AmmoDamageMap.Values['0001F66B'] := '48';
  
  // 5mm Round
  AmmoDamageMap.Values['0001F66C'] := '18';
  
  // Shotgun Shell
  AmmoDamageMap.Values['0001F673'] := '120';
  
  // .38 Round
  AmmoDamageMap.Values['0004CE87'] := '14';
  
  // Fusion Core
  AmmoDamageMap.Values['00075FE4'] := '120';
  
  // .44 Round
  AmmoDamageMap.Values['0009221C'] := '34';
  
  // Fusion Cell
  AmmoDamageMap.Values['000C1897'] := '35';
  
  // Missile
  AmmoDamageMap.Values['000CABA3'] := '350';
  
  // Flamer Fuel
  AmmoDamageMap.Values['000CAC78'] := '8';
  
  // Gamma Round
  AmmoDamageMap.Values['000DF279'] := '20';
  
  // Mini Nuke
  AmmoDamageMap.Values['000E6B2E'] := '1200';
  
  // Cannonball
  AmmoDamageMap.Values['000FD11C'] := '250';
  
  // Railway Spike
  AmmoDamageMap.Values['000FE269'] := '55';
  
  // 2mm Electromagnetic Cartridge
  AmmoDamageMap.Values['0018ABDF'] := '80';
  
  // Cryo Cell
  AmmoDamageMap.Values['0018ABE2'] := '25';
  
  // Harpoon (Far Harbor)
  AmmoDamageMap.Values['03010B80'] := '85';
  
  // .45-70 Caliber
  AmmoDamageMap.Values['0302C8B1'] := '68';
  
  // 7.62 Round (Handmade)
  AmmoDamageMap.Values['06037897'] := '48';
  
  // === MODDED AMMO ===

  // 8 Gauge Shell
  AmmoDamageMap.Values['FE00E001'] := '85';
  
  // 4 Gauge Shell
  AmmoDamageMap.Values['FE00E005'] := '110';
  
  // Needler Cartridge
  AmmoDamageMap.Values['FE00E01C'] := '18';
  
  // .30-30 Round
  AmmoDamageMap.Values['FE00E022'] := '38';
  
  // 7.62mm Rimmed Round
  AmmoDamageMap.Values['FE00E029'] := '52';
  
  // 9x39mm Round
  AmmoDamageMap.Values['FE00E030'] := '36';
  
  // Fission Battery
  AmmoDamageMap.Values['FE00E058'] := '60';
  
  // Gyrojet Round
  AmmoDamageMap.Values['FE00E061'] := '60';
  
  // Pyro Cell
  AmmoDamageMap.Values['FE00E06D'] := '8';
  
  // Plasma Fuse
  AmmoDamageMap.Values['FE00E075'] := '55';
  
  // 300 Magnum Round
  AmmoDamageMap.Values['FE00E0BB'] := '65';
  
  // BB Pellet
  AmmoDamageMap.Values['FE00E6C8'] := '4';
  
  // Nail
  AmmoDamageMap.Values['FE00E6C9'] := '12';
  
  // 7.62mm Tokarev Round
  AmmoDamageMap.Values['FE00E6CA'] := '18';
  
  // 4.7mm Caseless Round
  AmmoDamageMap.Values['FE00E6CB'] := '19';
  
  // .50 Caliber Ball
  AmmoDamageMap.Values['FE00E6CC'] := '140';
  
  // .30 Carbine
  AmmoDamageMap.Values['FE00E6D6'] := '28';
  
  // .303 Round
  AmmoDamageMap.Values['FE00E6D7'] := '46';
  
  // .280 Round
  AmmoDamageMap.Values['FE00E6D8'] := '45';
  
  // Plasma Core
  AmmoDamageMap.Values['FE00E6DD'] := '70';
  
  // .30-06 Round
  AmmoDamageMap.Values['FE00E6E2'] := '54';
  
  // 8mm Round
  AmmoDamageMap.Values['FE00E6E3'] := '56';
  
  // 20mm Round
  AmmoDamageMap.Values['FE00E6E4'] := '180';
  
  // .40 Round
  AmmoDamageMap.Values['FE00E6EE'] := '18';
  
  // .455 Round
  AmmoDamageMap.Values['FE00E716'] := '22';
  
  // 5.7mm Round
  AmmoDamageMap.Values['FE00E717'] := '20';
  
  // .410 Gauge Shell
  AmmoDamageMap.Values['FE00E796'] := '90';
  
  // 6.5mm Round
  AmmoDamageMap.Values['FE00E7A1'] := '45';
  
  // 5.45mm Round
  AmmoDamageMap.Values['FE00E7A2'] := '29';
  
  // Dart
  AmmoDamageMap.Values['FE00E7EE'] := '10';
  
  // 14mm Round
  AmmoDamageMap.Values['FE00E7EF'] := '140';
  
  // Arrow
  AmmoDamageMap.Values['FE00E7F0'] := '28';
  
  // .500 Express Round
  AmmoDamageMap.Values['FE00E7F3'] := '60';
  
  // Crossbow Bolt
  AmmoDamageMap.Values['FE00E7F4'] := '34';
  
  // .25 Round
  AmmoDamageMap.Values['FE00E812'] := '10';
  
  // Electron Charge Pack
  AmmoDamageMap.Values['FE00EFA8'] := '45';
  
  // .223 Round
  AmmoDamageMap.Values['FE00EFAA'] := '30';
  
  // 20 Gauge Shell
  AmmoDamageMap.Values['FE00EFAC'] := '40';
  
  // 12.7mm Round
  AmmoDamageMap.Values['FE00EFAE'] := '140';
  
  // 9mm Round
  AmmoDamageMap.Values['FE00EFAF'] := '16';
  
  // .32 Round
  AmmoDamageMap.Values['FE00EFB0'] := '12';
  
  // .22 Round
  AmmoDamageMap.Values['FE00EFB1'] := '8';
  
  // .357 Round
  AmmoDamageMap.Values['FE00EFB2'] := '26';
  
  // 25mm Grenade Round
  AmmoDamageMap.Values['FE00EFC6'] := '180';
  
  // 40mm Grenade Round
  AmmoDamageMap.Values['FE00EFC7'] := '220';
  
  // Rocket
  AmmoDamageMap.Values['FE00EFC8'] := '300';
  
  // .44-40 Round
  AmmoDamageMap.Values['FE00EFCA'] := '24';
  
  // Energy Cell
  AmmoDamageMap.Values['FE00EFD3'] := '30';
  
  // 6.8x43mm SPC
  AmmoDamageMap.Values['FE042001'] := '36';
  
  // .300 AAC Blackout
  AmmoDamageMap.Values['FE042002'] := '34';
  
  // 6.5 Creedmoor
  AmmoDamageMap.Values['FE042006'] := '50';
  
  // .300 Precision Rifle Cartridge
  AmmoDamageMap.Values['FE04200C'] := '72';
  
  // .300 Norma Magnum
  AmmoDamageMap.Values['FE04200D'] := '75';
  
  // .338 Norma Magnum
  AmmoDamageMap.Values['FE042010'] := '90';
  
  // 7.62x51mm NATO
  AmmoDamageMap.Values['FE042013'] := '48';
  
  // .458 SOCOM
  AmmoDamageMap.Values['FE042016'] := '70';
  
  // .408 Cheyenne Tactical
  AmmoDamageMap.Values['FE042019'] := '115';
  
  // 5.8x42mm DBP87
  AmmoDamageMap.Values['FE042022'] := '31';
  
  // 13.2x92mm Mauser Anti-Tank
  AmmoDamageMap.Values['FE042025'] := '175';
  
  // .700 Nitro Express
  AmmoDamageMap.Values['FE042028'] := '210';
  
  // .300 Winchester Magnum
  AmmoDamageMap.Values['FE04202B'] := '65';
  
  // 4.6x30mm
  AmmoDamageMap.Values['FE04202E'] := '18';
  
  // 12.7x108mm Anti-Materiel
  AmmoDamageMap.Values['FE042031'] := '155';
  
  // .338 Lapua Magnum
  AmmoDamageMap.Values['FE0420AE'] := '85';
  
  // .50 Beowulf
  AmmoDamageMap.Values['FE0420C4'] := '62';
  
  // .416 Barrett
  AmmoDamageMap.Values['FE0420CE'] := '135';
  
end;

//===========================================================================
// Initialize - called before processing
function Initialize: integer;
begin
  Result := 0;
  UpdatedCount := 0;
  InitializeAmmoDamageMap;
  
  AddMessage('============================================');
  AddMessage('Setting Ammunition Damage Values');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Set the damage value for ammunition
function SetAmmoDamage(ammo: IInterface; damage: integer): boolean;
var
  dataElement, dnamElement: IInterface;
begin
  Result := False;
  
  dnamElement := ElementBySignature(ammo, 'DNAM');
  if not Assigned(dnamElement) then Exit;
  
  dataElement := ElementByPath(dnamElement, 'Damage');
  if not Assigned(dataElement) then
    dataElement := ElementByName(dnamElement, 'Damage');
  
  if not Assigned(dataElement) then Exit;
  
  SetEditValue(dataElement, IntToStr(damage));
  Result := (GetEditValue(dataElement) = IntToStr(damage));
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  ammoFormID: string;
  damageStr: string;
  damage: integer;
  edid: string;
  editableRecord: IInterface;
begin
  Result := 0;
  
  if Signature(e) <> 'AMMO' then Exit;
  
  edid := EditorID(e);
  ammoFormID := IntToHex(GetLoadOrderFormID(e), 8);
  
  damageStr := AmmoDamageMap.Values[ammoFormID];
  if damageStr = '' then begin
    AddMessage('Skipped (not in map): ' + edid + ' [FormID: ' + ammoFormID + ']');
    Exit;
  end;
  
  damage := StrToInt(damageStr);
  damage := damage * 10;
  editableRecord := e;
  
  if not IsEditable(e) then begin
    editableRecord := WinningOverride(e);
    if not IsEditable(editableRecord) then begin
      AddMessage('Error: Cannot edit ' + edid + ' (select from your plugin, not master)');
      Exit;
    end;
  end;
  
  if SetAmmoDamage(editableRecord, damage) then begin
    Inc(UpdatedCount);
    AddMessage('Updated: ' + edid + ' -> ' + IntToStr(damage) + ' damage');
  end else begin
    AddMessage('Failed: ' + edid);
  end;
end;

//===========================================================================
// Finalize - called after processing all records
function Finalize: integer;
begin
  Result := 0;
  
  AddMessage('');
  AddMessage('============================================');
  AddMessage('Done! Updated ' + IntToStr(UpdatedCount) + ' ammo record(s)');
  AddMessage('============================================');
  
  AmmoDamageMap.Free;
end;

end.
