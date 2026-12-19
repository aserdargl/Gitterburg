# Weave profil ve katı model ayarları

## İlk örgüyü oluşturma

1. **Gövde** ile biçimi ve boyutları seçin.
2. **Örgü** ile deseni ve bölme sayılarını ayarlayın.
3. **Katı** ile tel kesitini ve ölçüsünü belirleyip **Oluştur** düğmesine basın.

Üst şeritte **Sarma**, **Profil** ve **Deform** düğmelerinin ana kısmı ilk aracı açar. Sağdaki ok aynı gruptaki diğer araçları gösterir.

| Düğme | Doğrudan açılan araç | Okla erişilen diğer araçlar |
| --- | --- | --- |
| Sarma | Sarma | Kesim, Çerçeve, Kayışlar |
| Profil | Profil | Eksen |
| Deform | Değiştiriciler | FFD |

**Örgü** paneli gövdeyle ortak biçim ve ölçüleri doğrudan gösterir. Üst şeritte **Katı** tel kesitini ve üretim komutlarını, **Kalınlık** üst oranı, kalınlık eğrisini, sınırları ve uç oranlarını, **RustFEM** ise analiz ayarlarını açar. Üç düğme aynı katı üzerinde çalışır.

## Mikrometre ölçeğinde örgü

Üst şeridin sağındaki **Birim** listesinden **µm** seçin. Uzunlukları doğrudan mikrometre cinsinden girebilirsiniz. Örneğin 4,25 µm çap için alana `4,25` yazın. **mm** seçerseniz aynı çap 0,00425 mm olarak görünür. Birim seçimi hatırlanır. Geometri, açı, yüzde ve adetler değişmez. Proje ve dışa aktarma ölçüleri mm olarak kalır. Tel çapı ve et kalınlığı için alt sınır 0,1 µm'dir.

Örnek olarak 40 µm çaplı ve 60 µm yüksekliğinde bir silindirde 8 çevre bölmesi, 4 katman ve Izgara desenini seçin. **Katı** panelinde daire çapını 4,25 µm, iç yapıyı **İçi boş**, et kalınlığını 0,75 µm yapın. **Kalınlık** panelinde üst oranı %90 ve minimum genişliği 1,25 µm olarak ayarlayın. Alt çubukta ağ birimi `um` olarak görünür. Manuel ağ aralığını 0,35 µm seçip **Katı → Oluştur** düğmesine basın.

Önceden kaydedilmiş kalınlık sınırları küçük çapları etkileyebilir. **Kalınlık** panelinde minimum genişliği kontrol edin. Ağ aralığını küçültmek bellek ihtiyacını artırır. Üretim sınırları modelin toplam boyutlarına ve ağ aralığına bağlıdır.

**Sarma → Alt sarma tanımı** listesinden **Açı** veya **Bitiş** seçin. Örneğin başlangıç 10° ve sarma açısı 180° ise bitiş 190° olur. Giriş yöntemini değiştirmek geometriyi korur.

## Unsur ağacında önceki bir adımı düzenleme

Bir satırı açtığınızda önizleme o adımda durur. Örneğin **Örgü → Değiştiriciler → Yoğunluk** sırasıyla çalışırken **Değiştiriciler** satırında yoğunluk değişikliğini görmezsiniz. Sonraki adımların işaretleri ve ayarları korunur. **Uygula** ile sonraki adımları da içeren sonucu görebilirsiniz. **Katı** çıktısını güncellemek için **Oluştur** düğmesini kullanın.

Gövde başlangıçta, katı çıktı en sonda yer alır. Aradaki işlemler ekleme sırasıyla kaydedilir. Önceki sürümlerde bu sıra kaydedilmediğinden eski projeler eski ağaç düzeniyle açılır.

## Örgü çizgilerini katıya dönüştürme

Mevcut örgüyü açın ve üst araç çubuğunda **Katı (Solid)** düğmesine basın. **Tel ve çıktı** bölümünde daire, elips, kare veya dikdörtgen kesiti seçin. Boyutlar telin dış ölçüleridir. **İç yapı** eski projelerde **Dolu** olarak açılır.

**İçi boş** seçildiğinde **Et kalınlığı (mm)** alanı görünür. Örneğin 2 mm çap ve 0,5 mm et kalınlığı, 1 mm iç çap verir. Elipste her iki yarı eksenden, dikdörtgende her kenardan bu değer çıkarılır. Et kalınlığı, tel boyunca en dar dış ölçünün yarısından küçük olmalıdır.

**Oluştur** ile modeli üretin. Kesişen kanallar birleşir ve serbest uçlar açık kalır. Kapak plakaları kanalları kapatabilir. Otomatik ağ, et kalınlığı ile en dar iç yarıçapın her birinde en az iki aralık kullanır. İnce duvarlar daha fazla bellek gerektirir.

## Çizimi yardımcı eleman olarak kullanma

Boş projede **Unsur ekle → Çizim (Sketch)** ile başlayabilirsiniz. Çizim ağaçta ilk sırada kalır. XZ, YZ veya XY düzlemini seçin. Ana görünüm seçilen düzleme döner.

- Sol tuşla tıklayarak noktaları sırayla ekleyin veya ilk çizgiyi basılı tutup sürükleyin. Bir noktayı taşımak için üzerine basıp sürükleyin.
- Sağ tıklama veya Ctrl+Z son noktayı kaldırır. Esc sürüklemeyi iptal eder. Alt + sol tuşla döndürün, sağ tuşla kaydırın, tekerlekle yakınlaşın.
- **Uygula** veya Enter ile bitirin. Ardından **Gövde** veya **Örgü** ekleyin. **Yolu izle** seçilmişse yeni geometri çizime uyar. Çizimi düzenlemek için ağaçtan tekrar seçin. Önceki adıma döndüğünüzde sonraki geometri geçici olarak gizlenir.
- Çizim yalnız ana görünümde yapılır. **Çiz** listesinden aracı seçin. **Çizgi** iki nokta alır. **Kırık çizgi**, **Spline** ve **Çokgen** için noktaları sırayla tıklayın. Spline seçilen noktalardan geçer. Çokgen son noktayı ilkine bağlar.
- **Daire** için merkez ve çevrede bir nokta, **Elips** için merkez ve sınır kutusunun bir köşesini seçin. **Kare** ve **Dikdörtgen** karşılıklı iki köşeyle çizilir. İki noktalı şekilleri sürükleyerek de çizebilirsiniz.
- **Yeni** aynı araçla ayrı bir şekle başlar. Araç değişimi önceki şekli korur. **Şekil** listesinden düzenlenecek veya kılavuz olarak kullanılacak şekli seçin. Turuncu şekil seçilidir. Yeşil şekiller referans olarak kalır. **Sil** seçilen şekli kaldırır.

- **Yardımcı çizgi** geometriyi değiştirmez.
- **Merkezi hizala** başlangıç merkezini ilk noktaya taşır. İkinci nokta düzlemin dikey ekseninin yeni yönünü belirler. Kapalı şekillerde sınır kutusunun merkezi kullanılır.
- **Üst ucu uzat / Alt ucu uzat** karşı ucu sabit tutarak seçilen ucu çizgiye uydurur. Kutunun tüm genişliğini kapsayan, yatayda geri dönmeyen bir çizgi çizin. İçeri çizilen çizgi boyu kısaltır.
- **Yolu izle** açık çizgi veya spline boyunca kesitleri döndürmeden kaydırır. Dikeyde tek yönde ilerleyin. Örneğin XZ düzleminde (0, -40), (18, 0) ve (0, 40) noktaları 80 mm boyunda, ortası X yönünde 18 mm ötelenen bir örgü oluşturur.

Seçili şekil etkin Weave gövdesinin tamamına uygulanır. Kılavuzlar katıya tel olarak eklenmez. Çizim, profil ve eksen düzenlemelerinden sonra, FFD kafesinden önce değerlendirilir. **Uygula** ile onaylayın. Ağaçtaki işareti kaldırarak etkisini geçici olarak kapatabilirsiniz.

## Bir alttan bir üstten örgü

**Örgü → Desen → Üstten/alttan** ile iki çapraz telin geçiş sırası her katmanda değişir. Eski projeler ilk kesişimde hangi telin üstten geçtiğini korur.

## Uyarlamalı Sarmal

**Örgü → Desen → Uyarlamalı Sarmal** (Adaptive Helix) ile telleri eğri yüzey boyunca sarabilirsiniz. Örneğin **Sarma** ile bir tarama yükledikten sonra bu deseni seçin. Tel, hücrenin daralan bölümünde daha hızlı döner. İki tel geçişin ortasında aynı yüzey noktasını referans alır. Eğriliğe göre her çapraz tel parçasında 13, 25 veya 49 nokta kullanılır.

**Geçiş (% adım)** tellerin yüzeyden ne kadar ayrıldığını belirler. Bu değeri küçültürseniz teller yüzeye yaklaşır. **Bağlar** bölümünde tel çapına göre açıklığı kontrol edin. Düz kutu yüzlerinde standart çapraz geçiş korunur. Katı üretimi için **Katı → Oluştur** düğmesini kullanın.

## Gövdeyi ekleme ve düzenleme

**Gövde** seçili biçimi korur. Yeni projede başlangıç biçimi küredir. **Biçim** listesinden gövdeyi seçin ve milimetre cinsinden ölçülerini girin. Önizlemedeki renkli noktaları sürükleyerek de boyutları değiştirebilirsiniz. Görüş doğrultusuna paralel kalan bir eksen için modeli döndürün. Sürükleme sırasında Esc o ölçüyü geri alır.

**Uygula** ile değişiklikleri onaylayın. Sonradan düzenlemek için unsur ağacında **Gövde** satırına veya **Katı → Tel ve çıktı** bölümünde **Geometri düzenle** düğmesine tıklayın. **İptal** paneli açtığınız andaki ayarlara döner. Profil, eksen, değiştiriciler ve FFD kısayolları aynı gövdeye uygulanır.

Bir Weave tasarımında tek ana gövde vardır. Gövde, örgünün üzerinde kurulduğu geometridir. **Oluştur** tellerle kapakları birleştirerek üretim modelini oluşturur. Geometri değiştiğinde bu çıktıyı yeniden oluşturun.

## Gövde ağını düzenleme

**Gövde → Yüzeyi çek** altında **Yüzey ağını göster** ile üçgenleri görünür yapabilirsiniz. **Ağ sıklığı** başlangıç aralığını belirler. Yüzeyi çekerken uzayan üçgenlere yerel olarak yeni düğümler eklenir. Komşu üçgenler ortak kenarlarda aynı düğümleri kullanır. İşlem örgünün hücre ve katman sayılarını değiştirmez.

Çok küçük yarıçaplarda veya çok büyük çekmelerde sıklaştırma sınırına ulaşılabilir. Daha geniş bir çekme alanı veya daha yüksek başlangıç sıklığı seçebilirsiniz.

- **Shift + sol tık** en yakın görünür düğüme turuncu bir işaret koyar. Aynı düğüme tekrar Shift ile tıklayarak işareti kaldırabilirsiniz.
- **Ctrl + sol sürükleme** işaret üzerinde yalnızca o düğümü taşır. Başka bir yerde yarıçap ayarıyla yüzeyi çeker. Derinlik yönünde hareket için **Ctrl + Shift** ile sürükleyin.
- **Esc** sürüklemeyi iptal eder. **Ctrl + Z** son çekmeyi geri alır. İşaretler projede gövde biçimine ve ağ düzenine göre saklanır. Sıklığı değiştirirseniz eski işaretleri görmek için önceki seviyeye dönün.

## İlk deneme

1. **Örgü** panelinde silindiri seçin. **3B profil noktaları** seçeneğini açın ve renk haritasını **Kalınlık** yapın.
2. **Profil** panelinde referansı Z, birimi % seçin. **Hazır profil** listesinden **Kum saati** seçin. İki kesit ölçüsünü ayrı değiştirmek için birlikte düzenleme işaretini kaldırın. Noktaları grafikte veya model üzerinde sürükleyin.
3. **Yoğunluk** panelinde Z ekseni için **Merkez** profilini seçin. Önce sabit sayıyla deneyin. Ardından **Değişken bölme sayısı** seçeneğini açıp bölme sayılarını karşılaştırın.
4. **Katı** panelinde tel çapını ve alt kapak kalınlığını girin. **Kalınlık** düğmesinden **Artan** profilini seçin. **Katı** paneline dönüp **Oluştur** düğmesine basın.
5. Aynı panelin altında malzeme yoğunluğunu g/cm³ olarak girin. Katıyı tekrar üretmeden kütle değişimini izleyebilirsiniz.

## Ölçüler ve yorumlama

- **Profil** kesit ölçülerini ve dönüşü seçilen referans eksenine göre uygular. mm cinsinden değer temel kesit ölçüsüne göre ölçeklenir. Kürede kutup noktaları tek düğüm olarak kalır. Eğri dosyası iki ölçüyü ve dönüş açısını saklar. Başka bir eğri türüne aktarırken birinci kesit ölçüsünün normalize edilmiş katsayısı kullanılır.
- **Yoğunluk** katsayısı yerel tel sıklığını belirler. Çevre ve katman sayıları değişken bölmede de 24 değerini aşabilir. Büyük ağlarda bellek tüketimi ve önizleme süresi artar. Bütün biçimlerde komşu katmanların düğüm sayıları değişebilir. Farklı sayılar arasında geçiş bağlantıları kullanılır. Uç çerçeveleri ve Sarma kesim sınırları ortak düğümler için korunur. Topoloji değişirse elle eklenen bağlantılar kendi ağ düzeninde saklanır.
- **Renk haritası** her telin orta örneğindeki yoğunluk katsayısını veya nominal genişliği gösterir. Kalınlık eğrileri son geometride Z, yarıçap ve çevre boyunca çarpılarak uygulanır. Alt ve üst katsayıları uçlara doğru yumuşak geçiş yapar. En son genişlik sınırları uygulanır.
- **Yüzeyler** örgü desenini, **Tel ve çıktı** düz kapakların kalınlığını ve merkez delik çapını ayarlar. Sıfır kalınlık plakayı kaldırır. Plaka uç düzleminin iki yanına eşit uzanır. Delik, plaka bölgesindeki telleri de keser. Şiddetli eğrilik ve serbest deformasyonda düz plakanın kenarlarını kontrol edin.
- **Bağlar** altındaki boşluk denetimi ortak uçlu telleri dışarıda bırakır ve kesitlerin üst sınırını kullanır. Bildirilen olası çakışmaları model üzerinde inceleyin.
- Bağıl yoğunluk, birleşik katı hacminin nominal geometri hacmine oranıdır. Gözeneklilik bunun bire tamamlayıcısıdır. Örneğin 18 mm çapında, 24 mm yüksekliğinde bir silindirin referans hacmi 6.107,26 mm³ olur. Kütle hesabı katı hacmi ve girilen malzeme yoğunluğunu kullanır.

## Referans hacmi

Örgünün açık yüzleri hesapta sanal olarak kapatılır. Kürenin kesilmiş kutupları, torusun orta boşluğu ve Sarma sektörünün dışında kalan hacim referansa girmez. Sarma kesim pencereleri, tel aralıkları ve plaka delikleri malzeme miktarını değiştirir. Düz kapaklar ve tellerin nominal yüzeyden dışarı taşan kısımları da katı hacmine dahildir.

Z grafiği, her düzlemdeki yaklaşık malzeme alanını aynı seviyenin nominal kesit alanına böler. Referans alanı sıfır olan seviyeler gösterilmez. Yerel veya toplam oran %100 değerini geçebilir. Toplam oran %100 değerini geçince gözeneklilik yerine uyarı görünür. Eğri eksen, bükme ve FFD için dönüşüm uygulanmış yüzey sayısal olarak tümleştirilir. Kendi üzerine katlanan yüzeylerde bu ölçüm güvenilir değildir.

## Dışa aktarım

**Ağ JSON** tel merkez hatlarını mm cinsinden ve bağlantıları 1 tabanlı düğüm numaralarıyla kaydeder. Eğriler doğru parçalarına bölünür. Plakalar ve tel kesitleri parametre olarak saklanır. Bu dosya bir RustFEM analiz girdisi değildir.

**STL**, **STEP** ve **RustMech** için güncel katıyı oluşturun. RustMech aktarımı yerel tasarım havuzunu kullanır. Analiz için RustMech içinde uygun hacim ağı, malzeme ve sınır koşulları tanımlanmalıdır.

## RustFEM panelinde analiz

**TET4 VTU** aynı voksel ağının hücrelerini altı dörtyüzlüye böler. RustMech ağ içe aktarımında mm birimini seçin.

**Çöz + JSON** yerel RustFEM ile Z doğrultusunda doğrusal basma analizi yapar. Homojen izotropik malzeme, sabitlenmiş uçlar ve HEX8 voksel ağı kullanılır. FEM adımını mm, elastisite modülünü GPa ve basmayı yüzde cinsinden girin. Başlangıç değerleri örnektir. Uygulama RUSTMECH_RUSTFEM_EXEC değişkenini, PATH üzerindeki RustFEM programını ve yerel RustMech derleme önbelleğini kontrol eder. Çözücü bulunamazsa dosyadan seçebilirsiniz.

Ağ hacmi, katı hacminden farklı olabilir. İnce tellerde adımı küçültüp sonuçların değişimini karşılaştırın. Bağlantısız ağlar çözümden önce reddedilir. Tepki kuvveti ve en yüksek von Mises gerilmesi, çözüm ayarlarıyla birlikte kaydedilir. Yalnızca doğrusal küçük şekil değiştirme varsayımının uygun olduğu durumlarda kullanın.

