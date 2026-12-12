MJ CLASSROOM / MJ Quest V0.04 β
GitHub Pages: main / root。ZIPを展開し、内容物をリポジトリのルートにアップロード。ZIPそのものはアップロードしない。旧data/A.json～G.jsonは読み込まない。公開URLは従来と同じ。
625問は章別のdata/c08～c10から読み込む。教材は医学的最終審査前。第7章は目次のみ。Daily Questは専用教材待ち。
更新後はページを再読込しV0.04表示を確認。旧Service Workerが残る場合は全タブを閉じ再度開く。学習記録は既存localStorageキーを維持。
Daily Quest追加時: data/daily_quest.json はA～Gをキーに持ち、各キーの内部構造は章別規格と同じ。B.questionsにdaily_type（A/B/C）、related_references（chapter,chapter_title,pages配列,topic）、connection_summaryを追加。data/daily-index.jsonをenabled:trueに変更し、SWキャッシュ版も更新する。開始日2026-12-12 JST（暫定）。
検証: JS構文、各章の既存validate関数、625問のID整合性。ローカルHTTP接続がブラウザ側ポリシーで遮断されたため実機操作・オフライン未検証。
