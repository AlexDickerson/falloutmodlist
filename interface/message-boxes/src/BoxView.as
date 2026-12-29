package
{
	import flash.display.Sprite;
	import flash.events.MouseEvent;
	import flash.text.TextField;
	import flash.text.TextFormat;
	import flash.utils.getTimer;

	// The message box in our look. Keeps its height: long texts and lists scroll.
	public class BoxView
	{
		private static const ROW:Number = 29.3;
		private static const PAD:Number = 2.4 * Look.REM;
		private static const ABOVE:Number = 1.7 * Look.REM;
		private static const BELOW:Number = 1.6 * Look.REM;
		private static const GAP:Number = 1.3 * Look.REM;
		private static const MOST:Number = 590;		// height, keys not included
		private static const MOST_ROWS:int = 10;
		private static const SETTLE:int = 250;		// ms

		private var box:Object;
		private var back:Sprite;
		private var hud:Sprite;
		private var front:Sprite;
		private var cover:Sprite;
		private var marks:Sprite;	// selection and scroll bars
		private var rows:Array;
		private var texts:Array;
		private var body:TextField;
		private var first:int;
		private var left:Number;
		private var wide:Number;
		private var top:Number;
		private var opened:int;
		private var mouseX:Number;
		private var mouseY:Number;

		public function BoxView(a_box:Object, a_back:Sprite, a_hud:Sprite, a_front:Sprite, a_cover:Sprite)
		{
			super();
			box = a_box;
			back = a_back;
			hud = a_hud;
			front = a_front;
			cover = a_cover;
		}

		public function clear():void
		{
			Look.empty(back);
			Look.empty(hud);
			Look.empty(front);
		}

		public function show(a_body:String, a_answers:Array, a_selected:int, a_pad:Boolean):void
		{
			clear();
			opened = getTimer();
			mouseX = mouseY = NaN;
			rows = [];
			texts = [];
			first = 0;
			for each (var a:Object in a_answers) { texts.push(Look.words(a.text)); }
			if (texts.length == 0) { texts.push("OK"); }

			// A long text gets a wider box and smaller letters.
			var shown:int = Math.min(texts.length, MOST_ROWS);
			var width:Number = 46 * Look.REM;
			say(a_body, 1.35 * Look.REM, width - 2 * PAD);
			if (body.textHeight > 200) {
				width = 56 * Look.REM;
				front.removeChild(body);
				say(a_body, 1.2 * Look.REM, width - 2 * PAD);
			}
			if (body.textHeight > 260) { shown = Math.min(shown, 5); }
			var list:Number = GAP + shown * ROW;
			var said:Number = Math.min(body.textHeight, MOST - ABOVE - BELOW - list);
			body.height = said + 5;
			var height:Number = ABOVE + said + list + BELOW;

			left = (Look.WIDE - width) / 2;
			wide = width - 2 * PAD;
			var y:Number = (Look.HIGH - height - 41) / 2;
			Look.cover(cover, left, y, width, height + 1.1 * Look.REM + Look.KEYS);
			Look.glass(back.graphics, left, y, width, height);
			Look.frame(hud.graphics, left, y, width, height);
			left += PAD;
			body.x = left - 2;
			body.y = y + ABOVE - 2;
			top = y + ABOVE + said + GAP;

			marks = new Sprite();
			hud.addChild(marks);
			for (var i:int = 0; i < shown; i++) {
				rows.push([line(false), line(true)]);
				addArea(i);
			}
			Look.keys(back, hud, front, y + height + 1.1 * Look.REM, [{ key: a_pad ? "A" : "E", does: "CHOOSE", click: box.accept }]);
			select(a_selected);
		}

		public function select(a_index:int):void
		{
			first = Math.max(Math.min(first, a_index), a_index - rows.length + 1);
			for (var i:int = 0; i < rows.length; i++) {
				for (var bold:int = 0; bold < 2; bold++) {
					var field:TextField = rows[i][bold];
					field.visible = (first + i == a_index) == (bold == 1);
					if (field.visible) {
						field.text = texts[first + i];
						Look.shrink(field, wide - 1.8 * Look.REM);
						Look.place(field, left + 0.9 * Look.REM, top + (i + 0.5) * ROW);
					}
				}
			}
			marks.graphics.clear();
			Look.bar(marks.graphics, left, top + (a_index - first) * ROW, wide, ROW);
			scrollBar(top, rows.length * ROW, first, rows.length, texts.length);
			scrollBar(body.y + 2, body.height - 5, body.scrollV - 1, body.bottomScrollV - body.scrollV + 1, body.numLines);
		}

		// Returns whether the text moved.
		public function scroll(a_lines:int, a_index:int):Boolean
		{
			var before:int = body.scrollV;
			body.scrollV = Math.max(1, Math.min(body.maxScrollV, before + a_lines));
			select(a_index);
			return body.scrollV != before;
		}

		private function say(a_body:String, a_size:Number, a_width:Number):void
		{
			body = Look.text(front, a_size, Look.WHITE, false, a_width);
			var format:TextFormat = body.defaultTextFormat;
			format.leading = 0.15 * a_size;
			body.defaultTextFormat = format;
			body.height = 2000;
			body.htmlText = a_body.replace(/\r\n?/g, "\n");
		}

		private function line(a_selected:Boolean):TextField
		{
			return Look.text(front, 1.35 * Look.REM, a_selected ? Look.INK : Look.WHITE, a_selected);
		}

		private function addArea(a_row:int):void
		{
			Look.area(hud, left, top + a_row * ROW, wide, ROW, function():void { box.answer(first + a_row); }, function(a_event:MouseEvent):void {
				if (moved(a_event)) { box.choose(first + a_row); }
			});
		}

		// A pointer that only happens to lie on an answer when the box opens, or when the keys are used, doesn't select it.
		private function moved(a_event:MouseEvent):Boolean
		{
			var before:Boolean = !isNaN(mouseX) && getTimer() - opened > SETTLE;
			var other:Boolean = a_event.stageX != mouseX || a_event.stageY != mouseY;
			mouseX = a_event.stageX;
			mouseY = a_event.stageY;
			return before && other;
		}

		private function scrollBar(a_y:Number, a_height:Number, a_first:int, a_shown:int, a_all:int):void
		{
			if (a_shown < a_all) {
				var x:Number = left + wide + 0.8 * Look.REM, width:Number = 0.6 * Look.REM;
				Look.rect(marks.graphics, Look.HUD, x, a_y, width, a_height, 0.16);
				Look.rect(marks.graphics, Look.HUD, x, a_y + a_height * a_first / a_all, width, a_height * a_shown / a_all);
			}
		}
	}
}
