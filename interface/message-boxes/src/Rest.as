package
{
	import flash.display.MovieClip;
	import flash.display.Shape;
	import flash.display.Sprite;
	import flash.events.Event;
	import flash.events.KeyboardEvent;
	import flash.events.MouseEvent;
	import flash.text.TextField;
	import flash.ui.Keyboard;

	// What the game sees as the sleep and wait screen. It reads and counts down hours, and answers the keys for OK and
	// itself. A click calls BGSCodeObj.Accept or Cancel, and so do E, Enter, Tab and Escape, in case they don't reach the
	// game's handlers. The game ignores a second Accept.
	public dynamic class Rest extends MovieClip
	{
		private static const MOST:int = 24;
		private static const KEY_E:uint = 69;
		private static const WIDTH:Number = 42 * Look.REM;
		private static const PAD:Number = 2.4 * Look.REM;
		private static const ROW:Number = 26.6;
		private static const STRIP:Number = 28.2;
		private static const DARK_AFTER:Number = 124 / 24;		// seconds, as in the game's own screen
		// Middle of the Commonwealth's sunrise (5 to 9) and sunset (17 to 21)
		private static const SUNRISE:Number = 7;
		private static const SUNSET:Number = 19;
		private static const TIMES:Array = [["Morning", 6], ["Noon", 12], ["Evening", 18], ["Midnight", 24]];

		public var BGSCodeObj:Object = {};
		// The game shows the menu only within the bounds of these two, and shades the first.
		public var BGRect_mc:MovieClip = new MovieClip();
		public var ButtonHintBar_mc:MovieClip = new MovieClip();

		private var left:int = 8;
		private var sleep:Boolean = false;
		private var busy:Boolean = false;
		private var pad:Boolean = false;
		private var pressed:uint = 0;		// E, Enter, Tab or Escape, while held
		private var hour:int = -1;		// -1 until the game has told the time
		private var minute:int = 0;
		private var goals:Array = [];
		private var back:Sprite;
		private var front:Sprite;
		private var hud:Sprite = new Sprite();
		private var night:Shape = new Shape();
		private var darkness:Number = 0;

		public function Rest()
		{
			super();
			addChild(BGRect_mc);
			ButtonHintBar_mc.bRedirectToButtonBarMenu = false;
			ButtonHintBar_mc.bUseShadedBackground = false;
			addChild(ButtonHintBar_mc);
			addChild(hud);
			addEventListener(Event.ADDED_TO_STAGE, onStage);
		}

		public function draw(a_back:Sprite, a_front:Sprite):void
		{
			night.graphics.beginFill(0);
			night.graphics.drawRect(-Look.WIDE, -Look.HIGH, 3 * Look.WIDE, 3 * Look.HIGH);
			night.graphics.endFill();
			night.alpha = 0;
			a_back.addChild(night);
			back = new Sprite();
			a_back.addChild(back);
			front = a_front;
			refresh();
		}

		// ------------------------------------------------------------ what the game uses
		public function get hours():* { return left; }
		public function set hours(a_hours:int):void { left = a_hours; refresh(); }
		public function get sleeping():Boolean { return sleep; }
		public function get waiting():Boolean { return busy; }
		public function set waiting(a_on:Boolean):void { SetWaiting(a_on); }
		public function SetSleeping(a_on:Boolean):void { sleep = a_on; pressed = 0; refresh(); }	// called on opening
		public function SetWaiting(a_on:Boolean):void { busy = a_on; refresh(); }
		public function ModifyHours(a_by:int):void { left = Math.max(0, Math.min(MOST, left + a_by)); refresh(); }
		public function SetPlatform(a_platform:uint, a_switch:Boolean):void { pad = a_platform != 0; refresh(); }
		public function SetSafeRect(a_x:Number, a_y:Number):void {}

		// The game's text is the date and the time, such as "10.23.287    9:05PM".
		public function SetCurrentTime(a_text:String):void
		{
			var found:Array = a_text.match(/(\d+):(\d\d)\s*([AP])M/i);
			hour = found ? int(found[1]) % 12 + (found[3].toUpperCase() == "P" ? 12 : 0) : -1;
			minute = found ? int(found[2]) : 0;
			refresh();
		}

		public function FadeInBackgroundRect():void
		{
			darkness = 0.001;
			refresh();
			addEventListener(Event.ENTER_FRAME, onDarker);
		}

		public function ProcessUserEvent(a_name:String, a_down:Boolean):void
		{
			if (!a_down && (a_name == "LTrigger" || a_name == "RTrigger")) {
				change(left + (a_name == "RTrigger" ? 5 : -5));
			}
		}

		// ------------------------------------------------------------ input
		private function onStage(a_event:Event):void
		{
			removeEventListener(Event.ADDED_TO_STAGE, onStage);
			stage.stageFocusRect = false;
			stage.focus = this;
			stage.addEventListener(KeyboardEvent.KEY_DOWN, onKeyDown);
			stage.addEventListener(KeyboardEvent.KEY_UP, onKeyUp);
			stage.addEventListener(MouseEvent.MOUSE_WHEEL, onWheel);
		}

		private function onKeyDown(a_event:KeyboardEvent):void
		{
			switch (a_event.keyCode) {
			case Keyboard.LEFT:
				change(left - 1);
				break;
			case Keyboard.RIGHT:
				change(left + 1);
				break;
			case Keyboard.UP:
				jump(-1);
				break;
			case Keyboard.DOWN:
				jump(1);
				break;
			case Keyboard.ENTER:
			case KEY_E:
			case Keyboard.TAB:
			case Keyboard.ESCAPE:
				pressed = a_event.keyCode;
				break;
			}
		}

		// Only a key that went down on this screen counts, so the E on a bed doesn't start the hours.
		private function onKeyUp(a_event:KeyboardEvent):void
		{
			if (pressed != 0 && a_event.keyCode == pressed) {
				pressed = 0;
				if (a_event.keyCode == Keyboard.ENTER || a_event.keyCode == KEY_E) {
					accept();
				} else {
					cancel();
				}
			}
		}

		private function onWheel(a_event:MouseEvent):void { change(left + (a_event.delta > 0 ? 1 : -1)); }

		private function change(a_hours:int):void
		{
			a_hours = Math.max(1, Math.min(MOST, a_hours));
			if (!busy && a_hours != left) {
				left = a_hours;
				refresh();
			}
		}

		// To the next of the times in the list, or by an hour if there is no list.
		private function jump(a_by:int):void
		{
			if (goals.length == 0) {
				change(left - a_by);
				return;
			}
			for (var i:int = a_by > 0 ? 0 : goals.length - 1; i >= 0 && i < goals.length; i += a_by) {
				if ((goals[i].hours - left) * a_by > 0) {
					change(goals[i].hours);
					return;
				}
			}
		}

		private function accept():void { if (!busy) { BGSCodeObj.Accept(); } }
		private function cancel():void { BGSCodeObj.Cancel(); }

		private function onDarker(a_event:Event):void
		{
			darkness += 1 / (DARK_AFTER * (stage ? stage.frameRate : 30));
			night.alpha = Math.min(1, darkness);
			if (darkness >= 1) {
				removeEventListener(Event.ENTER_FRAME, onDarker);
			}
		}

		// ------------------------------------------------------------ drawing
		private function clock(a_after:Number):String
		{
			var at:int = (hour + a_after) % 24;
			return (at < 10 ? "0" : "") + at + (minute < 10 ? ":0" : ":") + minute;
		}

		private function refresh():void
		{
			if (!back) {
				return;
			}
			Look.empty(back);
			Look.empty(hud);
			Look.empty(front);
			goals = [];
			var known:Boolean = hour >= 0;
			if (known && !busy) {
				for each (var t:Array in TIMES) {
					goals.push({ name: t[0], hours: (t[1] - hour + 23) % 24 + 1 });
				}
				goals.sortOn("hours", Array.NUMERIC);
			}

			var title:String = sleep ? "SLEEP" : "WAIT";
			var height:Number = (known ? 174 : 106) + (goals.length > 0 ? 20 + ROW * goals.length : 0);
			var x:Number = (Look.WIDE - WIDTH) / 2, y:Number = (Look.HIGH - height - 41) / 2, inner:Number = WIDTH - 2 * PAD;
			var name:TextField = Look.text(hud, 1.65 * Look.REM, Look.HUD, true);
			name.text = title;
			Look.place(name, x + 1.45 * Look.REM, y);
			Look.glass(back.graphics, x, y - 1.1 * Look.REM, WIDTH, height + 1.1 * Look.REM);
			Look.cover(BGRect_mc, x, y - 1.1 * Look.REM, WIDTH, height + 1.1 * Look.REM);
			if (darkness > 0) {
				Look.cover(ButtonHintBar_mc, 0, 0, Look.WIDE, Look.HIGH);
			} else {
				Look.cover(ButtonHintBar_mc, x, y - 1.1 * Look.REM, WIDTH, height + 2.2 * Look.REM + Look.KEYS);
			}
			Look.frame(hud.graphics, x, y, WIDTH, height, 0.9 * Look.REM, 2 * Look.REM + name.textWidth);

			x += PAD;
			number(x, y + 53);
			if (known) {
				var small:TextField = Look.text(front, 1.15 * Look.REM, Look.DIM), big:TextField = Look.text(front, 2.4 * Look.REM, Look.WHITE, true);
				small.text = busy ? "now" : "until";
				big.text = clock(busy ? 0 : left);
				Look.place(small, x + inner, y + 37, 1);
				Look.place(big, x + inner, y + 63, 1);
				day(x, y + 107, inner);
				for (var i:int = 0; i < goals.length; i++) {
					goal(goals[i], x, y + 174 + i * ROW, inner);
				}
			}
			var keys:Array = [{ key: pad ? "B" : "TAB", does: busy ? "STOP" : "CANCEL", click: cancel }];
			if (!busy) {
				keys.unshift({ key: pad ? "A" : "E", does: title, click: accept }, { key: "< >", does: "HOURS", click: null });
			}
			Look.keys(back, hud, front, y + height + 1.1 * Look.REM, keys);
		}

		private function number(a_x:Number, a_y:Number):void
		{
			const SIDE:Number = 1.3 * Look.REM, HALF:Number = 0.95 * Look.REM, GAP:Number = 1.2 * Look.REM, ROOM:Number = 6 * Look.REM;
			var value:TextField = Look.text(hud, 5 * Look.REM, Look.HUD, true), label:TextField = Look.text(front, 1.5 * Look.REM, Look.WHITE);
			value.text = String(left);
			label.text = (left == 1 ? "hour" : "hours") + (busy ? " left" : "");
			if (busy) {
				Look.place(value, a_x + ROOM / 2, a_y, 0.5);
				Look.place(label, a_x + ROOM + GAP, a_y);
				return;
			}
			var right:Number = a_x + SIDE + 2 * GAP + ROOM;
			Look.polygon(hud.graphics, Look.HUD, [a_x + SIDE, a_y - HALF, a_x + SIDE, a_y + HALF, a_x, a_y]);
			Look.polygon(hud.graphics, Look.HUD, [right, a_y - HALF, right + SIDE, a_y, right, a_y + HALF]);
			Look.area(hud, a_x - 8, a_y - HALF - 8, SIDE + 16, 2 * HALF + 16, function():void { change(left - 1); });
			Look.area(hud, right - 8, a_y - HALF - 8, SIDE + 16, 2 * HALF + 16, function():void { change(left + 1); });
			Look.place(value, a_x + SIDE + GAP + ROOM / 2, a_y, 0.5);
			Look.place(label, right + SIDE + GAP, a_y);
		}

		// The next 24 hours: daylight is lighter, and what will pass is covered up to a white line.
		private function day(a_x:Number, a_y:Number, a_width:Number):void
		{
			var one:Number = a_width / 24, now:Number = hour + minute / 60, passed:Number = left * one;
			Look.rect(hud.graphics, Look.HUD, a_x, a_y, a_width, STRIP, 0.12);
			for (var d:int = -1; d < 2; d++) {
				var rise:Number = SUNRISE + 24 * d - now, set:Number = SUNSET + 24 * d - now;
				var from:Number = Math.max(0, rise), to:Number = Math.min(24, set);
				if (to > from) {
					Look.rect(hud.graphics, Look.HUD, a_x + from * one, a_y, (to - from) * one, STRIP, 0.3);
				}
				part("day", from, to, a_x, a_y, one);
				part("night", Math.max(0, set), Math.min(24, rise + 24), a_x, a_y, one);
			}
			Look.rect(front.graphics, Look.WHITE, a_x, a_y, passed, STRIP, 0.2);
			Look.rect(front.graphics, Look.WHITE, a_x + passed - 3, a_y, 3, STRIP);
			for (var t:int = 0; t <= 24; t += 6) {
				var tick:TextField = Look.text(front, Look.REM, Look.DIM);
				tick.text = t == 0 ? "now" : clock(t);
				Look.place(tick, a_x + t * one, a_y + STRIP + 14, t == 0 ? 0 : t == 24 ? 1 : 0.5);
			}
		}

		private function part(a_name:String, a_from:Number, a_to:Number, a_x:Number, a_y:Number, a_one:Number):void
		{
			if (a_to - a_from <= 4) {
				return;
			}
			if (left > a_from && left < a_to) {		// not under the white line
				if (left - a_from > a_to - left) { a_to = left; } else { a_from = left; }
			}
			var label:TextField = Look.text(front, Look.REM, Look.WHITE, true);
			label.text = a_name;
			Look.place(label, a_x + (a_from + a_to) / 2 * a_one, a_y + STRIP / 2, 0.5);
		}

		private function goal(a_goal:Object, a_x:Number, a_y:Number, a_width:Number):void
		{
			const SIZE:Number = 1.25 * Look.REM, IN:Number = 0.9 * Look.REM;
			var on:Boolean = a_goal.hours == left, middle:Number = a_y + ROW / 2;
			if (on) {
				Look.bar(hud.graphics, a_x, a_y, a_width, ROW);
			}
			var name:TextField = Look.text(front, SIZE, on ? Look.INK : Look.WHITE, on), at:TextField = Look.text(front, SIZE, on ? Look.INK : Look.WHITE, on);
			var after:TextField = Look.text(on ? front : hud, SIZE, on ? Look.INK : Look.HUD, true);
			name.text = a_goal.name;
			at.text = clock(a_goal.hours);
			after.text = a_goal.hours + " h";
			Look.place(name, a_x + IN, middle);
			Look.place(at, a_x + a_width - 7.7 * Look.REM, middle, 1);
			Look.place(after, a_x + a_width - IN, middle, 1);
			Look.area(hud, a_x, a_y, a_width, ROW, function():void { change(a_goal.hours); });
		}
	}
}
