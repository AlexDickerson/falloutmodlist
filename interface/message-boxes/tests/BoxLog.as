package
{
	import flash.display.Sprite;
	import flash.events.KeyboardEvent;
	import flash.text.TextField;
	import flash.text.TextFormat;

	// The message box with a list of what reaches it on the screen, for looking for faults in the game.
	public class BoxLog extends Screen
	{
		private var field:TextField = new TextField();
		private var lines:Array = [];

		public function BoxLog()
		{
			super(new LoggedBox(say));
			graphics.beginFill(0xff0000);		// shows that the file is drawn at all
			graphics.drawRect(10, 10, 20, 20);
			graphics.endFill();
			field.defaultTextFormat = new TextFormat("$MAIN_Font", 13, 0xffff00);
			field.x = 10;
			field.y = 40;
			field.width = 420;
			field.height = 670;
			field.multiline = field.wordWrap = true;
			field.selectable = field.mouseEnabled = false;
			addChild(field);
			say("stage in constructor: " + (stage != null));
			try {
				LoggedBox(Menu_mc).draw(back, front);
				say("draw ok");
			} catch (e:Error) {
				say("draw: " + e);
			}
			if (stage) {
				stage.addEventListener(KeyboardEvent.KEY_DOWN, function(e:KeyboardEvent):void { say("down " + e.keyCode); });
				stage.addEventListener(KeyboardEvent.KEY_UP, function(e:KeyboardEvent):void { say("up " + e.keyCode); });
			}
		}

		private function say(a_text:String):void
		{
			lines.push(a_text);
			if (lines.length > 38) { lines.shift(); }
			field.text = lines.join("\n");
		}
	}
}
class LoggedBox extends Box
{
	private var say:Function;
	public function LoggedBox(a_say:Function) { super(); say = a_say; }

	override public function set bodyText(a_text:String):void { say("bodyText " + String(a_text).substr(0, 40)); super.bodyText = a_text; }
	override public function set buttonArray(a_answers:Array):void { say("buttonArray set, " + (a_answers ? a_answers.length : -1)); super.buttonArray = a_answers; }
	override public function set menuMode(a_on:Boolean):void { say("menuMode " + a_on); super.menuMode = a_on; }
	override public function SetPlatform(a_platform:uint, a_switch:Boolean):void { say("SetPlatform " + a_platform); super.SetPlatform(a_platform, a_switch); }
	override public function InvalidateMenu():void
	{
		say("InvalidateMenu, answers " + buttonArray.length + ", stage " + (stage != null));
		try { super.InvalidateMenu(); } catch (e:Error) { say("  threw " + e + "\n" + e.getStackTrace()); }
		Look.cover(BGRect_mc, 0, 0, Look.WIDE, Look.HIGH);
		state();
	}
	override public function choose(a_index:int):void
	{
		try { super.choose(a_index); } catch (e:Error) { say("  choose threw " + e); }
		say("choose " + a_index + ", now " + selectedIndex);
	}
	override public function answer(a_index:int):void
	{
		say("answer " + a_index + ", onButtonPress " + (BGSCodeObj ? typeof BGSCodeObj.onButtonPress : "no BGSCodeObj"));
		try { super.answer(a_index); } catch (e:Error) { say("  threw " + e); }
		state();
	}
	private function state():void
	{
		say("  visible " + visible + ", alpha " + alpha + ", at " + x + " " + y + ", size " + int(width) + " " + int(height) + (failed ? ", plain because of " + failed : ""));
	}
}
