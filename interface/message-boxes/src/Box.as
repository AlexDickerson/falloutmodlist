package
{
	import flash.display.MovieClip;
	import flash.display.Sprite;
	import flash.events.Event;
	import flash.events.KeyboardEvent;
	import flash.events.MouseEvent;
	import flash.ui.Keyboard;

	// What the game sees as the message box. It sets bodyText, fills buttonArray with { text, buttonIndex } and calls
	// InvalidateMenu. The answer goes back through BGSCodeObj.onButtonPress, with the buttonIndex the game gave.
	public dynamic class Box extends MovieClip
	{
		private static const KEY_E:uint = 69;

		public var BGSCodeObj:Object = {};
		// The game shows the menu only within the bounds of these two, as far as they are visible.
		public var BGRect_mc:MovieClip = new MovieClip();
		public var BGRectBlack_mc:MovieClip = new MovieClip();

		private var body:String = "";
		private var answers:Array = [];
		private var selected:int = 0;
		private var pressed:uint = 0;
		private var open:Boolean = false;
		private var pad:Boolean = false;
		public var failed:String;			// why the plain box is in use
		private var back:Sprite;
		private var front:Sprite;
		private var hud:Sprite = new Sprite();
		private var view:BoxView;
		private var plain:PlainView;		// in use once drawing in our look has failed

		public function Box()
		{
			super();
			addChild(BGRect_mc);
			addChild(BGRectBlack_mc);
			BGRectBlack_mc.visible = false;
			addChild(hud);
			visible = false;
			addEventListener(Event.ADDED_TO_STAGE, onStage);
		}

		// Where the parts go that don't have the HUD color.
		public function draw(a_back:Sprite, a_front:Sprite):void
		{
			back = a_back;
			front = a_front;
			back.visible = front.visible = false;
			view = new BoxView(this, back, hud, front, BGRect_mc);
		}

		public function get bodyText():String { return body; }
		public function set bodyText(a_text:String):void { body = a_text ? a_text : ""; }
		public function get buttonArray():Array { return answers; }
		public function set buttonArray(a_answers:Array):void { answers = a_answers ? a_answers : []; }
		public function get selectedIndex():uint { return selected; }
		public function set menuMode(a_on:Boolean):void {}
		public function ForceInit():void {}
		public function SetPlatform(a_platform:uint, a_switch:Boolean):void
		{
			if (pad != (a_platform != 0)) {
				pad = a_platform != 0;
				if (open) { show(); }
			}
		}
		public function SetSafeRect(a_x:Number, a_y:Number):void {}

		public function InvalidateMenu():void
		{
			selected = 0;
			pressed = 0;
			open = true;
			if (stage) {
				stage.stageFocusRect = false;
				stage.focus = this;
			}
			visible = back.visible = front.visible = true;
			show();
		}

		// A script waits for this box, so an error while drawing must not leave it without one.
		private function show():void
		{
			try {
				if (!plain) {
					view.show(body, answers, selected, pad);
					return;
				}
			} catch (e:Error) {
				toPlain(e);
			}
			plain.show(body, answers, selected);
		}

		private function toPlain(a_error:Error):void
		{
			failed = a_error.toString() + "\n" + a_error.getStackTrace();
			try { view.clear(); } catch (e:Error) {}
			hud.visible = false;
			plain = new PlainView(this);
			addChild(plain);
		}

		private function select():void
		{
			try {
				if (!plain) {
					view.select(selected);
					return;
				}
			} catch (e:Error) {
				toPlain(e);
				plain.show(body, answers, selected);
			}
			plain.select(selected);
		}

		public function choose(a_index:int):void
		{
			if (a_index != selected && a_index >= 0 && a_index < count) {
				selected = a_index;
				select();
				if (BGSCodeObj.PlayFocusSound != undefined) {
					BGSCodeObj.PlayFocusSound();
				}
			}
		}

		public function accept():void { answer(selected); }

		// One up or down. Past the first and last answer it moves a text that is too long for the box.
		private function step(a_by:int):void
		{
			if (selected + a_by >= 0 && selected + a_by < count) {
				choose(selected + a_by);
			} else if (!plain) {
				view.scroll(a_by, selected);
			}
		}

		public function answer(a_index:int):void
		{
			if (!open || a_index < 0 || a_index >= count) {
				return;
			}
			// Closed first: the game may show the next box before this call returns.
			open = false;
			BGSCodeObj.onButtonPress(answers.length > 0 ? answers[a_index].buttonIndex : 0);
		}

		private function get count():int { return Math.max(answers.length, 1); }

		private function onStage(a_event:Event):void
		{
			removeEventListener(Event.ADDED_TO_STAGE, onStage);
			stage.addEventListener(KeyboardEvent.KEY_DOWN, onKeyDown);
			stage.addEventListener(KeyboardEvent.KEY_UP, onKeyUp);
			stage.addEventListener(MouseEvent.MOUSE_WHEEL, onWheel);
		}

		private function onKeyDown(a_event:KeyboardEvent):void
		{
			switch (a_event.keyCode) {
			case Keyboard.UP:
				step(-1);
				break;
			case Keyboard.DOWN:
				step(1);
				break;
			case Keyboard.ENTER:
			case KEY_E:
				pressed = a_event.keyCode;
				break;
			}
		}

		// Only a key that went down in this box answers it, so the E that opened a menu or answered the last box doesn't.
		private function onKeyUp(a_event:KeyboardEvent):void
		{
			if (pressed != 0 && a_event.keyCode == pressed) {
				pressed = 0;
				answer(selected);
			}
		}

		private function onWheel(a_event:MouseEvent):void { step(a_event.delta < 0 ? 1 : -1); }
	}
}
