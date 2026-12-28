"use strict";

// Shared page startup. WebKit can allow pinch gestures despite viewport limits.
for (const type of ["gesturestart", "gesturechange"]) {
  document.addEventListener(type, event => event.preventDefault(), { passive: false, capture: true });
}

// Applies the saved Multi-Hue chat theme before first paint (FOUC prevention).
// Palette source: server/app/chat_web/themes.json.
(() => {
  const storageKey = "marui-chat-theme";
  const defaultThemeId = "linen-sage";
  const systemThemes = { light: defaultThemeId, dark: "linen-sage-dark" };
  const presets = [
    {
      id: "linen-sage",
      name: "린넨 · 더스티 블루 · 세이지",
      englishName: "Linen Sage",
      description: "따뜻한 린넨과 서늘한 블루가 넓게 보이고, 세이지는 전송과 캘린더에 가볍게 들어갑니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F9F7F3", bgSurface: "#FFFDF9", bgSubtle: "#DFE8F0",
        textMain: "#292C30", textMuted: "#5B6067", border: "#DED9D0",
        primary: "#243846", primaryContrast: "#FFFFFF", primarySoft: "#E0D7C7",
        secondary: "#425C4B", secondaryContrast: "#FFFFFF", secondarySoft: "#E6EDE6",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#EEE8DE",
        chatSend: "#D5E2D7", chatSendContrast: "#263D31",
      },
    },
    {
      id: "oat-rose-clay",
      name: "오트 · 세이지 · 로즈 클레이",
      englishName: "Oat Rose Clay",
      description: "오트 바탕에 세이지 말풍선을 두고, 작은 클레이 로즈 포인트로 온기를 더했습니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F8F4EE", bgSurface: "#FEFCF8", bgSubtle: "#E1E8DB",
        textMain: "#302C28", textMuted: "#605850", border: "#E3D8CC",
        primary: "#2B3C2A", primaryContrast: "#FFFFFF", primarySoft: "#E4D8C7",
        secondary: "#70463F", secondaryContrast: "#FFFFFF", secondarySoft: "#F2E5E1",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#EFE6DA",
        chatSend: "#E9D4CF", chatSendContrast: "#502F2A",
      },
    },
    {
      id: "pearl-mauve",
      name: "펄 그레이 · 모브 · 스틸 블루",
      englishName: "Pearl Mauve",
      description: "펄 그레이와 모브가 화면을 은은하게 물들이고, 스틸 블루가 작은 조작 요소를 정돈합니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F5F5F7", bgSurface: "#FCFCFE", bgSubtle: "#E9DFEA",
        textMain: "#2C2B34", textMuted: "#5C5A68", border: "#DDD9E2",
        primary: "#49334A", primaryContrast: "#FFFFFF", primarySoft: "#DDD8E4",
        secondary: "#3D596A", secondaryContrast: "#FFFFFF", secondarySoft: "#E5EDF2",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#E8E6EC",
        chatSend: "#D7E3E9", chatSendContrast: "#233D4A",
      },
    },
    {
      id: "cream-apricot",
      name: "크림 · 살구 · 올리브",
      englishName: "Cream Apricot",
      description: "크림색 탐색 영역에 살구빛 말풍선과 올리브 전송 버튼을 놓았습니다. 햇빛이 드는 공간처럼 밝고 따뜻합니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FAF7EE", bgSurface: "#FFFCF4", bgSubtle: "#F1DAC9",
        textMain: "#332D25", textMuted: "#62574C", border: "#E7DECB",
        primary: "#563D32", primaryContrast: "#FFFFFF", primarySoft: "#E5D9BD",
        secondary: "#4C5837", secondaryContrast: "#FFFFFF", secondarySoft: "#EBEDD9",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#F0E7D2",
        chatSend: "#DDE2C5", chatSendContrast: "#344125",
      },
    },
    {
      id: "cocoa-powder-blue",
      name: "코코아 · 파우더 블루 · 샌드",
      englishName: "Cocoa Powder Blue",
      description: "코코아빛 탐색 영역에 파우더 블루 말풍선이 가볍게 떠 있고, 전송은 마른 모래색으로 이어집니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F7F3F0", bgSurface: "#FEFBF8", bgSubtle: "#DCE8F1",
        textMain: "#322C29", textMuted: "#635850", border: "#E4D9D1",
        primary: "#263A4D", primaryContrast: "#FFFFFF", primarySoft: "#DECFC4",
        secondary: "#665333", secondaryContrast: "#FFFFFF", secondarySoft: "#F0E7CF",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#EBE1DA",
        chatSend: "#EADAAD", chatSendContrast: "#4D3D24",
      },
    },
    {
      id: "sand-rose",
      name: "샌드 · 말린 장미 · 월넛",
      englishName: "Sand Rose",
      description: "따뜻한 샌드 위에 말린 장미색과 회갈색 월넛을 얹었습니다. 핑크가 좁은 면에만 부드럽게 보입니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F9F5EF", bgSurface: "#FEFBF6", bgSubtle: "#EEDDE1",
        textMain: "#352D28", textMuted: "#64594F", border: "#E5DACB",
        primary: "#593942", primaryContrast: "#FFFFFF", primarySoft: "#E4D6C3",
        secondary: "#624C40", secondaryContrast: "#FFFFFF", secondarySoft: "#EDE4DA",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#EEE4D6",
        chatSend: "#DDD2C7", chatSendContrast: "#46382F",
      },
    },
    {
      id: "pebble-seaglass",
      name: "조약돌 · 씨글라스 · 안개 보라",
      englishName: "Pebble Seaglass",
      description: "회색 조약돌, 유리처럼 흐린 청록, 안개 보라가 만나는 조합입니다. 밝고 서늘한 쪽에 가깝습니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F4F6F5", bgSurface: "#FCFEFD", bgSubtle: "#D7E9E5",
        textMain: "#283332", textMuted: "#536361", border: "#D6E0DB",
        primary: "#2C4843", primaryContrast: "#FFFFFF", primarySoft: "#D7E2DC",
        secondary: "#5F4F71", secondaryContrast: "#FFFFFF", secondarySoft: "#ECE6F3",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#E3E9E6",
        chatSend: "#DDD7EB", chatSendContrast: "#423952",
      },
    },
    {
      id: "denim-ochre",
      name: "데님 그레이 · 스카이 · 오커",
      englishName: "Denim Ochre",
      description: "데님 회색과 옅은 하늘색이 화면을 이끌고, 오커색 전송 버튼이 작은 온기를 더합니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F3F6F8", bgSurface: "#FCFDFE", bgSubtle: "#D8EAF5",
        textMain: "#26323D", textMuted: "#526170", border: "#D6E0E8",
        primary: "#293F52", primaryContrast: "#FFFFFF", primarySoft: "#D2DFE8",
        secondary: "#645332", secondaryContrast: "#FFFFFF", secondarySoft: "#F1E9D1",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#E1E8EE",
        chatSend: "#E8DBB5", chatSendContrast: "#483B20",
      },
    },
    {
      id: "fog-eucalyptus",
      name: "포그 · 유칼립투스 · 페일 핑크",
      englishName: "Fog Eucalyptus",
      description: "안개 낀 회색 위에 유칼립투스 그린이 넓게 보이고, 거의 흰빛에 가까운 핑크가 전송 영역에만 들어갑니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F5F7F6", bgSurface: "#FCFEFD", bgSubtle: "#DCEAE1",
        textMain: "#283531", textMuted: "#51645B", border: "#D6E1DB",
        primary: "#2D4539", primaryContrast: "#FFFFFF", primarySoft: "#D8E4DE",
        secondary: "#72515D", secondaryContrast: "#FFFFFF", secondarySoft: "#F1E8EC",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#E4EBE8",
        chatSend: "#EADBE0", chatSendContrast: "#503440",
      },
    },
    {
      id: "ivory-blueberry",
      name: "아이보리 · 블루베리 · 버터",
      englishName: "Ivory Blueberry",
      description: "아이보리 바탕에 옅은 블루베리색 말풍선과 버터색 전송 버튼을 둡니다. 보라와 노랑의 온도 차이가 은은하게 보입니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FAF8F1", bgSurface: "#FFFDF7", bgSubtle: "#E3E1F1",
        textMain: "#302E36", textMuted: "#5F5A64", border: "#E4DED0",
        primary: "#393951", primaryContrast: "#FFFFFF", primarySoft: "#E4DAC4",
        secondary: "#675A39", secondaryContrast: "#FFFFFF", secondarySoft: "#F3EDD5",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#EEE8D9",
        chatSend: "#EAE1B7", chatSendContrast: "#473D26",
      },
    },
    {
      id: "mist-terracotta",
      name: "클레이 베이지 · 미스트 틸 · 테라코타",
      englishName: "Mist Terracotta",
      description: "클레이 베이지와 흐린 틸이 화면의 온도를 나누고, 테라코타를 전송 버튼과 캘린더에만 가볍게 씁니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F8F4EF", bgSurface: "#FEFBF7", bgSubtle: "#D9E9E7",
        textMain: "#312D28", textMuted: "#60584F", border: "#E2D8CA",
        primary: "#294642", primaryContrast: "#FFFFFF", primarySoft: "#DDD1C1",
        secondary: "#754B3E", secondaryContrast: "#FFFFFF", secondarySoft: "#F1E2DB",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#EAE2D6",
        chatSend: "#EBD3CA", chatSendContrast: "#512F26",
      },
    },
    {
      id: "mushroom-fig",
      name: "머시룸 · 무화과 · 페일 민트",
      englishName: "Mushroom Fig",
      description: "회갈색 탐색 영역에 말린 무화과색 말풍선과 페일 민트 버튼을 놓아 색온도를 살짝 교차시켰습니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F6F3F1", bgSurface: "#FDFBF9", bgSubtle: "#E8DCE6",
        textMain: "#322D32", textMuted: "#645961", border: "#E2D8D5",
        primary: "#513A4D", primaryContrast: "#FFFFFF", primarySoft: "#DED0CC",
        secondary: "#466656", secondaryContrast: "#FFFFFF", secondarySoft: "#E5EEE8",
        danger: "#AD3249", dangerSoft: "#FAE7E9", chatChrome: "#EAE2DD",
        chatSend: "#D7E8DF", chatSendContrast: "#2C4438",
      },
    },
    {
      id: "paper-indigo",
      name: "페이퍼 인디고",
      englishName: "Paper Indigo",
      description: "종이 질감의 아이보리 바탕에 잉크 인디고(메인)와 머스타드 오커(보조)를 매치한 서재 감성 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F9F7F2", bgSurface: "#FFFFFF", bgSubtle: "#EEEAE0",
        textMain: "#23232A", textMuted: "#6A6873", border: "#E3DED2",
        primary: "#3D4A8A", primaryContrast: "#FFFFFF", primarySoft: "#E8EAF6",
        secondary: "#B8842E", secondaryContrast: "#FFFFFF", secondarySoft: "#F8F1E1",
        danger: "#C64848", dangerSoft: "#FDEBEB",
      },
    },
    {
      id: "pure-white",
      name: "퓨어 화이트",
      englishName: "Pure White",
      description: "순백의 화이트 바탕에 또렷한 차콜(메인)과 모던 블루(보조)로 가장 깔끔하고 선명한 화이트 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F4F5F7",
        textMain: "#111827", textMuted: "#5B6472", border: "#E5E7EB",
        primary: "#1F2937", primaryContrast: "#FFFFFF", primarySoft: "#F1F3F5",
        secondary: "#2563EB", secondaryContrast: "#FFFFFF", secondarySoft: "#EFF6FF",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "linen-sage-dark",
      name: "린넨 · 더스티 블루 · 세이지",
      englishName: "Linen Sage Dark",
      description: "따뜻한 린넨과 서늘한 블루가 넓게 보이고, 세이지는 전송과 캘린더에 가볍게 들어갑니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#252622", bgSurface: "#2E302C", bgSubtle: "#384550",
        textMain: "#EFEEE8", textMuted: "#C3C3BA", border: "#454844",
        primary: "#99AD9E", primaryContrast: "#202C25", primarySoft: "#444137",
        secondary: "#C1D6C5", secondaryContrast: "#1B261E", secondarySoft: "#39463D",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#33312A",
        chatSend: "#99AD9E", chatSendContrast: "#202C25",
      },
    },
    {
      id: "oat-rose-clay-dark",
      name: "오트 · 세이지 · 로즈 클레이",
      englishName: "Oat Rose Clay Dark",
      description: "오트 바탕에 세이지 말풍선을 두고, 작은 클레이 로즈 포인트로 온기를 더했습니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#2C2721", bgSurface: "#353029", bgSubtle: "#3C493C",
        textMain: "#F4EDE4", textMuted: "#CDC0B2", border: "#4E4339",
        primary: "#C2A09A", primaryContrast: "#362623", primarySoft: "#4D4134",
        secondary: "#E9C9C1", secondaryContrast: "#1B261E", secondarySoft: "#4A3835",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#3C332A",
        chatSend: "#C2A09A", chatSendContrast: "#362623",
      },
    },
    {
      id: "pearl-mauve-dark",
      name: "펄 그레이 · 모브 · 스틸 블루",
      englishName: "Pearl Mauve Dark",
      description: "펄 그레이와 모브가 화면을 은은하게 물들이고, 스틸 블루가 작은 조작 요소를 정돈합니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#27262C", bgSurface: "#302F36", bgSubtle: "#45394A",
        textMain: "#EFEDF4", textMuted: "#C8C4D0", border: "#49434E",
        primary: "#9AAEBE", primaryContrast: "#243039", primarySoft: "#494252",
        secondary: "#C4D7E2", secondaryContrast: "#1B261E", secondarySoft: "#38444E",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#383440",
        chatSend: "#9AAEBE", chatSendContrast: "#243039",
      },
    },
    {
      id: "cream-apricot-dark",
      name: "크림 · 살구 · 올리브",
      englishName: "Cream Apricot Dark",
      description: "크림색 탐색 영역에 살구빛 말풍선과 올리브 전송 버튼을 놓았습니다. 햇빛이 드는 공간처럼 밝고 따뜻합니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#2C2821", bgSurface: "#353128", bgSubtle: "#584137",
        textMain: "#F5EDE1", textMuted: "#CDC1B1", border: "#51473A",
        primary: "#AFB38F", primaryContrast: "#292F1C", primarySoft: "#4D4436",
        secondary: "#DCE5BB", secondaryContrast: "#1B261E", secondarySoft: "#444935",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#3C352A",
        chatSend: "#AFB38F", chatSendContrast: "#292F1C",
      },
    },
    {
      id: "cocoa-powder-blue-dark",
      name: "코코아 · 파우더 블루 · 샌드",
      englishName: "Cocoa Powder Blue Dark",
      description: "코코아빛 탐색 영역에 파우더 블루 말풍선이 가볍게 떠 있고, 전송은 마른 모래색으로 이어집니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#2B2523", bgSurface: "#352D2A", bgSubtle: "#3B4959",
        textMain: "#F4EDE8", textMuted: "#CBBFB7", border: "#4F413A",
        primary: "#C5B48B", primaryContrast: "#342C1C", primarySoft: "#51413A",
        secondary: "#EADAB7", secondaryContrast: "#1B261E", secondarySoft: "#4A4232",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#3E312C",
        chatSend: "#C5B48B", chatSendContrast: "#342C1C",
      },
    },
    {
      id: "sand-rose-dark",
      name: "샌드 · 말린 장미 · 월넛",
      englishName: "Sand Rose Dark",
      description: "따뜻한 샌드 위에 말린 장미색과 회갈색 월넛을 얹었습니다. 핑크가 좁은 면에만 부드럽게 보입니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#2B2522", bgSurface: "#352E29", bgSubtle: "#533C44",
        textMain: "#F4ECE5", textMuted: "#CDBEB2", border: "#4D4137",
        primary: "#B6A494", primaryContrast: "#382D25", primarySoft: "#4C4035",
        secondary: "#E4CFC0", secondaryContrast: "#1B261E", secondarySoft: "#493B33",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#3C332B",
        chatSend: "#B6A494", chatSendContrast: "#382D25",
      },
    },
    {
      id: "pebble-seaglass-dark",
      name: "조약돌 · 씨글라스 · 안개 보라",
      englishName: "Pebble Seaglass Dark",
      description: "회색 조약돌, 유리처럼 흐린 청록, 안개 보라가 만나는 조합입니다. 밝고 서늘한 쪽에 가깝습니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#252A29", bgSurface: "#2F3533", bgSubtle: "#364D47",
        textMain: "#EFF4F1", textMuted: "#BFCBC5", border: "#444E49",
        primary: "#AEA3BD", primaryContrast: "#30273B", primarySoft: "#424F49",
        secondary: "#DCD0EE", secondaryContrast: "#1B261E", secondarySoft: "#453C51",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#333C39",
        chatSend: "#AEA3BD", chatSendContrast: "#30273B",
      },
    },
    {
      id: "denim-ochre-dark",
      name: "데님 그레이 · 스카이 · 오커",
      englishName: "Denim Ochre Dark",
      description: "데님 회색과 옅은 하늘색이 화면을 이끌고, 오커색 전송 버튼이 작은 온기를 더합니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#24292F", bgSurface: "#2D343C", bgSubtle: "#364D60",
        textMain: "#ECF2F8", textMuted: "#BCC8D5", border: "#424E5B",
        primary: "#C2B082", primaryContrast: "#332B19", primarySoft: "#425160",
        secondary: "#E9D8AC", secondaryContrast: "#1B261E", secondarySoft: "#4A4230",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#333F4B",
        chatSend: "#C2B082", chatSendContrast: "#332B19",
      },
    },
    {
      id: "fog-eucalyptus-dark",
      name: "포그 · 유칼립투스 · 페일 핑크",
      englishName: "Fog Eucalyptus Dark",
      description: "안개 낀 회색 위에 유칼립투스 그린이 넓게 보이고, 거의 흰빛에 가까운 핑크가 전송 영역에만 들어갑니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#252A27", bgSurface: "#2F3531", bgSubtle: "#374D41",
        textMain: "#EEF4EF", textMuted: "#BDCAC0", border: "#435248",
        primary: "#BDA4AF", primaryContrast: "#352632", primarySoft: "#425249",
        secondary: "#EECDD9", secondaryContrast: "#1B261E", secondarySoft: "#4B3A42",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#343E37",
        chatSend: "#BDA4AF", chatSendContrast: "#352632",
      },
    },
    {
      id: "ivory-blueberry-dark",
      name: "아이보리 · 블루베리 · 버터",
      englishName: "Ivory Blueberry Dark",
      description: "아이보리 바탕에 옅은 블루베리색 말풍선과 버터색 전송 버튼을 둡니다. 보라와 노랑의 온도 차이가 은은하게 보입니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#2C2926", bgSurface: "#36312D", bgSubtle: "#43425C",
        textMain: "#F5F0E8", textMuted: "#CCBFAF", border: "#4D443A",
        primary: "#BDB489", primaryContrast: "#302B1B", primarySoft: "#4D4438",
        secondary: "#EBDFAC", secondaryContrast: "#1B261E", secondarySoft: "#48432E",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#3D362D",
        chatSend: "#BDB489", chatSendContrast: "#302B1B",
      },
    },
    {
      id: "mist-terracotta-dark",
      name: "클레이 베이지 · 미스트 틸 · 테라코타",
      englishName: "Mist Terracotta Dark",
      description: "클레이 베이지와 흐린 틸이 화면의 온도를 나누고, 테라코타를 전송 버튼과 캘린더에만 가볍게 씁니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#2C2823", bgSurface: "#373029", bgSubtle: "#354E4C",
        textMain: "#F5EDE5", textMuted: "#CEC0B3", border: "#51443A",
        primary: "#C29D90", primaryContrast: "#36251F", primarySoft: "#4F4135",
        secondary: "#EAC3B4", secondaryContrast: "#1B261E", secondarySoft: "#4E3932",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#3D342A",
        chatSend: "#C29D90", chatSendContrast: "#36251F",
      },
    },
    {
      id: "mushroom-fig-dark",
      name: "머시룸 · 무화과 · 페일 민트",
      englishName: "Mushroom Fig Dark",
      description: "회갈색 탐색 영역에 말린 무화과색 말풍선과 페일 민트 버튼을 놓아 색온도를 살짝 교차시켰습니다.",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#2A2629", bgSurface: "#342E33", bgSubtle: "#503A4E",
        textMain: "#F4ECF1", textMuted: "#CEBFC9", border: "#4E424B",
        primary: "#A1B6A8", primaryContrast: "#22342A", primarySoft: "#4D4049",
        secondary: "#C2E1D1", secondaryContrast: "#1B261E", secondarySoft: "#38483F",
        danger: "#F18E97", dangerSoft: "#492B34", chatChrome: "#3B3338",
        chatSend: "#A1B6A8", chatSendContrast: "#22342A",
      },
    },
  ];

  const cssTokenMap = {
    bgBase: "--bg-base",
    bgSurface: "--bg-surface",
    bgSubtle: "--bg-subtle",
    textMain: "--text-main",
    textMuted: "--text-muted",
    border: "--border",
    primary: "--primary",
    primaryContrast: "--primary-contrast",
    primarySoft: "--primary-soft",
    secondary: "--secondary",
    secondaryContrast: "--secondary-contrast",
    secondarySoft: "--secondary-soft",
    danger: "--danger",
    dangerSoft: "--danger-soft",
    chatChrome: "--chat-chrome",
    chatSend: "--chat-send",
    chatSendContrast: "--chat-send-contrast",
  };

  const byId = new Map(presets.map(preset => [preset.id, preset]));
  const legacy = new Map(Object.entries({
    "botanical-terracotta": "linen-sage",
    "nordic-amber": "denim-ochre",
    "matcha-plum": "oat-rose-clay",
    "coastal-coral": "mist-terracotta",
    "lavender-sage": "pearl-mauve",
    "midnight-amber": "linen-sage-dark",
    "forest-copper": "fog-eucalyptus-dark",
    "espresso-rose": "sand-rose-dark",
    "obsidian-cyan": "denim-ochre-dark",
    claude: "linen-sage",
    "claude-dark": "linen-sage-dark",
    ocean: "mist-terracotta",
    forest: "linen-sage",
    lavender: "pearl-mauve",
    rose: "sand-rose-dark",
    mono: "denim-ochre",
    midnight: "linen-sage-dark",
    "warm-paper": "linen-sage",
    "soft-lavender": "pearl-mauve",
    "mono-stone": "denim-ochre",
    "matcha-sage": "linen-sage",
    "nordic-mist": "denim-ochre",
    "blush-peach": "mist-terracotta",
    "butter-cream": "paper-indigo",
    "ocean-mint": "mist-terracotta",
    "sakura-milk": "pearl-mauve",
    "apricot-sunset": "linen-sage",
    "sand-olive": "oat-rose-clay",
    "indigo-linen": "paper-indigo",
    "cloud-ice": "mist-terracotta",
    "white-cobalt": "paper-indigo",
    "white-emerald": "linen-sage",
    "white-violet": "pearl-mauve",
    "white-raspberry": "oat-rose-clay",
    "white-tangerine": "linen-sage",
    "white-lagoon": "mist-terracotta",
    "charcoal-ink": "linen-sage-dark",
    "midnight-slate": "denim-ochre-dark",
    "espresso-dark": "sand-rose-dark",
    "forest-night": "fog-eucalyptus-dark",
    "velvet-plum": "denim-ochre-dark",
    "obsidian-oled": "denim-ochre-dark",
    "rosewood-amber": "sand-rose-dark",
  }));

  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)");
  const nativeTheme = navigator.userAgent.includes("MaruiAndroidThemeBars");
  let choice = "auto";

  function normalize(id) {
    if (id === null || id === undefined || id === "") return "auto";
    if (id === "auto" || byId.has(id)) return id;
    return legacy.get(id) || defaultThemeId;
  }

  function resolve(id) {
    const normalized = normalize(id);
    if (normalized !== "auto") return normalized;
    const dark = nativeTheme ? top.prompt("marui-system-mode") === "dark" : prefersDark.matches;
    return dark ? systemThemes.dark : systemThemes.light;
  }

  function luminance(hex) {
    const [r, g, b] = hex.slice(1).match(/../g).map(pair => {
      const s = parseInt(pair, 16) / 255;
      return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }

  // Keep the palette hue, moving only low-contrast text towards the theme's ink.
  function readable(foreground, background, ink) {
    const bg = luminance(background);
    for (let n = 0; n <= 100; n += 2) {
      const candidate = "#" + [1, 3, 5].map(i => {
        const channel = hex => parseInt(hex.slice(i, i + 2), 16);
        return Math.round((channel(foreground) * (100 - n) + channel(ink) * n) / 100).toString(16).padStart(2, "0");
      }).join("");
      const fg = luminance(candidate);
      if ((Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05) >= 4.55) return candidate;
    }
    return ink;
  }

  const pureWhiteAccentKey = "marui-pure-white-accent";
  const pureWhiteDefaultAccent = "#1F2937";
  const pureWhitePresets = [
    { hex: "#1F2937", name: "차콜" },
    { hex: "#2563EB", name: "블루" },
    { hex: "#2F6F4E", name: "그린" },
    { hex: "#0D9488", name: "틸" },
    { hex: "#6D4AFF", name: "바이올렛" },
    { hex: "#DB2777", name: "로즈" },
    { hex: "#D97706", name: "앰버" },
    { hex: "#DC2626", name: "레드" },
  ];

  function normalizeHex(raw) {
    if (typeof raw !== "string") return "";
    const cleaned = raw.trim().toUpperCase().replace(/^#/, "");
    return /^[0-9A-F]{6}$/.test(cleaned) ? `#${cleaned}` : "";
  }

  function blendHex(hexA, hexB, ratio) {
    return "#" + [1, 3, 5].map(i => {
      const a = parseInt(hexA.slice(i, i + 2), 16);
      const b = parseInt(hexB.slice(i, i + 2), 16);
      return Math.round(a * (1 - ratio) + b * ratio).toString(16).padStart(2, "0");
    }).join("").toUpperCase();
  }

  function getPureWhiteAccent() {
    try {
      const savedAccent = normalizeHex(localStorage.getItem(pureWhiteAccentKey) || "");
      return savedAccent || pureWhiteDefaultAccent;
    } catch {
      return pureWhiteDefaultAccent;
    }
  }

  function effectiveTokens(theme) {
    if (theme.id !== "pure-white") return theme.tokens;
    const custom = getPureWhiteAccent();
    if (custom === pureWhiteDefaultAccent) return theme.tokens;
    const contrast = luminance(custom) > 0.52 ? "#111827" : "#FFFFFF";
    const soft = blendHex(custom, "#FFFFFF", 0.88);
    return { ...theme.tokens, primary: custom, primaryContrast: contrast, primarySoft: soft };
  }

  function paint(element, id) {
    const theme = byId.get(id) || byId.get(defaultThemeId);
    const t = effectiveTokens(theme);
    element.setAttribute("data-theme", theme.id);
    element.dataset.mode = theme.mode;
    element.style.colorScheme = theme.mode;
    // Set CSS custom properties immediately to avoid any FOUC before themes.css parses.
    for (const [key, cssVar] of Object.entries(cssTokenMap)) {
      if (t[key]) element.style.setProperty(cssVar, t[key]);
      else element.style.removeProperty(cssVar);
    }
    const a = luminance(t.primary), b = luminance(t.primarySoft);
    const contrast = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    element.style.setProperty("--active-text", contrast >= 4.5 ? "var(--primary)" : "var(--link)");
    return { ...theme, tokens: t };
  }

  function apply(id, persist) {
    choice = normalize(id);
    if (persist) {
      try { localStorage.setItem(storageKey, choice); } catch { /* Storage may be unavailable. */ }
    }
    const root = document.documentElement;
    const theme = paint(root, resolve(choice));
    const t = theme.tokens;
    root.style.setProperty("--approval-action", readable(t.primary, t.bgSurface, t.textMain));
    root.style.setProperty("--approval-emphasis", readable(t.primary, t.primarySoft, t.textMain));
    root.style.setProperty("--approval-secondary", readable(t.textMuted, t.bgSurface, t.textMain));
    root.style.setProperty("--secondary-readable", readable(t.secondary, t.bgSurface, t.textMain));
    root.style.setProperty("--secondary-soft-readable", readable(t.secondary, t.secondarySoft, t.textMain));
    // Tint two keyword colors with the current chat palette.
    const blend = (a,b,w) => "#" + [1,3,5].map(i => {
      const channel = x => parseInt(x.slice(i,i+2),16)
      return Math.round(channel(a)*(1-w)+channel(b)*w).toString(16).padStart(2,"0")
    }).join("")
    const hues = [t.primary, blend("#4487db",t.primary,.18)]
    hues.forEach((hue,i)=>{
      const bg=blend(t.bgSurface,hue,theme.isDark ? .32 : .23)
      root.style.setProperty("--tag-bg-"+(i+1),bg)
      root.style.setProperty("--tag-fg-"+(i+1),readable(hue,bg,t.textMain))
    })
    root.dataset.themeChoice = choice;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = meta.dataset.bar === "chat" ? (t.chatChrome || t.bgBase) : t.bgBase;
    if (nativeTheme) top.prompt("marui-theme-bars", theme.mode + " " + t.bgBase);
    window.dispatchEvent(new Event("marui-theme-change"));
  }

  function setPureWhiteAccent(hex) {
    const normalized = normalizeHex(hex);
    if (!normalized) return;
    try { localStorage.setItem(pureWhiteAccentKey, normalized); } catch { /* Storage may be unavailable. */ }
    apply(choice, false);
  }

  let saved = null;
  try { saved = localStorage.getItem(storageKey); } catch { /* Use the system theme. */ }
  apply(saved, saved !== null && normalize(saved) !== saved);
  prefersDark.addEventListener("change", () => { if (choice === "auto") apply(choice, false); });
  window.addEventListener("storage", event => {
    if (event.key === storageKey || event.key === pureWhiteAccentKey || event.key === null) {
      apply(event.key === storageKey ? event.newValue : choice, false);
    }
  });
  window.chatTheme = {
    defaultThemeId,
    presets,
    pureWhitePresets,
    systemThemes,
    paint,
    resolve,
    getTheme: id => byId.get(resolve(id)) || byId.get(defaultThemeId),
    current: () => choice,
    set: id => apply(id, true),
    pureWhiteAccent: getPureWhiteAccent,
    setPureWhiteAccent,
  };
})();
