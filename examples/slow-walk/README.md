# 느린 산책 · Slow Walk

이미지 없이 한국어 제목, 본문, 행동 버튼과 세 가지 관찰 항목을 구성하는 가상의 모임 소개 페이지입니다. 모델 호출이나 추가 이미지·글꼴 다운로드 없이 저장소에 포함된 Wanted Sans Variable 원본 글꼴로 작업 흐름을 확인합니다. `brief.json`의 문구와 항목 순서, `requirements.json`의 승인된 역할을 그대로 유지합니다. `response.json`은 이 예제의 작성자가 선택 목록에서 고른 p2 응답입니다. 모델이 생성한 결과가 아닙니다.

Python 3.11 이상, POSIX 셸, 글꼴 파일의 정확한 로컬 읽기 및 출력 디렉터리의 하드링크 생성을 지원하는 파일시스템이 필요합니다. [호스트 및 파일시스템 호환 조건](../../docs/workflow.md#host-and-filesystem-prerequisites)을 참고하세요. 코어는 표준 라이브러리를 사용합니다. 글꼴 파일은 저장소에 포함되어 있으며 별도 설치나 네트워크 호출이 없습니다. Wanted Sans Variable의 원본 [OFL 1.1 고지](../../font-packs/wanted/OFL.txt)는 함께 유지됩니다. [글꼴 및 지원 범위](../../docs/fonts.md)를 참고하세요.

저장소 루트에서 실행합니다. 매번 새 작업 디렉터리를 사용합니다.

```sh
(
set -eu
root="$(pwd -P)"
sample="$root/examples/slow-walk"
work="$(mktemp -d)"
work="$(cd "$work" && pwd -P)"
fonts="$root/font-packs"
brief="$sample/brief.json"
req="$sample/requirements.json"

python -m dmh plan "$brief" --requirements "$req" --font-pack-root "$fonts"
python -m dmh freeze "$brief" --requirements "$req" --font-pack-root "$fonts" \
  --frame-out "$work/frame.json" > "$work/packet.json"
python -m dmh resolve "$brief" "$work/frame.json" "$sample/response.json" \
  --requirements "$req" --recipe-out "$work/selected.json"
python -m dmh build "$brief" "$work/selected.json" \
  --font-pack-root "$fonts" --out "$work/candidate"
python -m dmh evaluate "$brief" "$req" "$work/candidate/index.html"

rc=0
python -m dmh check "$brief" "$work/selected.json" \
  --page "$work/candidate/index.html" --browser none > "$work/check.json" || rc=$?
cat "$work/check.json"
test "$rc" -eq 3
python - "$work/check.json" <<'PY_CHECK'
import json, sys
from pathlib import Path
report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if not (report.get("status") == "static_pass_render_unobserved"
        and report.get("canonical_page_match") is True):
    raise SystemExit("Expected exact canonical static pass; inspect the report")
PY_CHECK
printf '%s\n' "$work/candidate/index.html"
)
```

`plan`은 가능한 구성을 표시하고 `freeze`는 선택 목록과 별도 컨트롤러 프레임을 고정합니다. 예제의 p2 선택을 `resolve`하여 승인된 레시피를 얻고 `build`로 새 정적 HTML과 정확한 글꼴 파일을 생성합니다. `evaluate`는 원래 요구사항의 문구·역할·순서를 레시피와 독립적으로 검사합니다. 마지막 `check --browser none`은 정적 검사 통과 및 브라우저 관찰 없음(`static_pass_render_unobserved`)일 때 코드 3을 반환합니다. 출력 상태와 정적 오류 항목을 확인하세요. 다른 실패나 리뷰 필요 상태를 성공으로 취급하지 않습니다.

출력된 `index.html`을 로컬 브라우저에서 열어 데스크톱·태블릿·좁은 화면의 한국어 줄바꿈과 여백, 글꼴 로딩, "관찰 방식 보기"의 이동 및 전체 내용을 확인하세요. 모델 성능, 실제 개별 글리프 선택, 완전한 접근성이나 모든 환경에서의 동작을 입증하는 예제가 아닙니다.

예제의 가상 문구와 JSON은 이 저장소의 MIT 라이선스 범위에 포함됩니다. 글꼴은 자체 원본 OFL 고지를 따릅니다. 외부 레퍼런스, 브랜드 이미지 및 평가 입력을 재사용하지 않습니다.
