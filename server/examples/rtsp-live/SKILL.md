---
name: rtsp-live
description: 일반 대화와 Instant에서 보관함 계정을 연결한 카메라의 RTSP 실시간 영상 카드를 표시합니다.
---
# RTSP 실시간 보기

신뢰하는 사설망에서 사용자가 지정한 카메라의 확인된 사설 IPv4와 stream1 또는 stream2를 사용합니다. 서비스나 예약에서 실행하지 않습니다. 현재 도구를 검색하고 tool_describe에서 버전을 확인합니다. 일반·Instant 채팅의 preview:true인 .marui.json 한 장에 stream.label, stream.tool_id, stream.version, stream.arguments를 지정합니다. arguments에는 device와 stream만 넣습니다. 도구를 직접 호출하거나 인증 주소를 만들지 않습니다. 사용자가 재생을 누르면 설정된 도구·계정 사용 정책을 확인합니다. 계정은 해당 도구와 IPv4 대상에 연결합니다. 연결과 인증 실패를 구분하고 자동 재시도하지 않습니다. 무음으로 도구 실행 시간 안에서 초당 최대 60장의 JPEG를 보여 줍니다. 녹화하지 않습니다.
