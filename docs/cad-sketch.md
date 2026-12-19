# Gitterburg CAD çizim kılavuzu

**CAD → Region Studio → Sketch** ile ana pencerede çizime geçin. Studio görünümüne dönmek için sağ alttaki dönüş düğmesini kullanın. Sekmeler arasında geçişte taslak korunur. Uzunluklar mm, açılar derece cinsindendir.

## İlk parça ve delik

1. XY düzleminde Dikdörtgen seçin. Karşılıklı köşeleri (-30, -20) ve (30, 20) olarak girin. Her noktayı **+** ile ekleyin veya ızgarada tıklayın.
2. Extrude, Birleştir ve 20 mm derinlik seçip **İşlemi uygula** düğmesine basın.
3. Yeni çizim açın. Daire için önce merkezi (0, 0), sonra çember üzerindeki noktayı (10, 0) seçin. Kes ve 20 mm derinlik ile işlemi uygulayın.
4. Önizlemede sürükleyerek parçayı döndürün. Tekerlekle yakınlaştırın. Çizimde orta tuşla kaydırın, sağ tıkla son noktayı geri alın.
5. Geçmişten bir adım seçip **Düzenle** ile ölçüleri değiştirin. İşlemi uyguladığınızda sonraki adımlar da yeniden hesaplanır.

## Sweep ve Revolve

- **Sweep** için önce kapalı profili çizin. Çizim listesinden **Yol** seçin. Başlangıç profilin sınır kutusunun merkezidir. İlk parça düzlem normali N boyunca gider. Örneğin 5 mm yarıçaplı bir daire için (0, 25) ve (30, 25) noktaları 90 derece dönüş verir. Yol tipi olarak kırık çizgi veya spline seçebilirsiniz. Keskin dönüşlerde profilin kendi üzerine katlanmadığını kontrol edin.
- **Revolve** için profili çizimin dikey ekseninin tek tarafında tutun. Örneğin XY üzerinde (10, 0) ve (15, 20) köşeli dikdörtgeni 360 derece döndürerek içi boş silindir oluşturun.
- Ofset ve pozitif Extrude yönü XY için +Z, XZ için -Y, YZ için +X olur. Ters yönde ilerlemek için negatif derinlik girin. Kesikli çizgiler mevcut gövdenin izdüşümüdür.

## Çok kesitli Loft

1. **Loft** seçin. Kesit 1 için (-20, -15) ve (20, 15) köşeleriyle dikdörtgen çizin.
2. **Çizim → Kesit 2** ile ikinci kesite geçin. Derinliği 20 mm, U eğimini 12° yapın. (-14, -12) ve (14, 12) köşeli bir dikdörtgen çizin.
3. **+ Kesit** ile Kesit 3 ekleyin. Derinliği 40 mm, V eğimini -24° yapın. Son profil olarak daire seçin. Merkez (5, 0), çevre noktası (14, 0) olsun.
4. **3B önizleme** ile kontrol edip işlemi uygulayın. Daha fazla kesit ekleyebilir, Çizim listesinden önceki kesitlere dönebilir veya ilk kesit dışındakileri silebilirsiniz. En az iki kesit gerekir.

Derinlik ilk kesitten itibaren ana düzlem normalindeki konumdur. Örneğin 20 ve 40 mm değerleri ardışık kesitler arasında 20 mm bırakır. Döndürme kesitin yerel orijini çevresinde önce U, sonra dönen V ekseninde yapılır. Kesikli çizgi önceki kesitin yerel koordinatlarını gösterir. Gerçek konum ve yönleri 3B önizlemede kontrol edin.

## Açık spline ve Sweep yolu

**Açık spline** işlemini seçin ve en az iki farklı nokta işaretleyin. İşlemi uygulayarak eğriyi geçmişe ekleyin. Bağımsız eğriler JSON tasarımında saklanır. STEP çıktısı için bir katı gerekir.

**Sweep** işleminde kapalı bir profil çizin. **Yol tipi** listesinden kaydettiğiniz spline numarasını seçin. İlk nokta profil merkezine taşınır ve diğer noktalar ona göre kopyalanır. Kaynak eğrideki sonraki değişiklikler kopyayı değiştirmez. Yeni bir yol çizmek için **Çizim → Yol** ve **Yol tipi → Spline** seçin. Başlangıç (0, 0) otomatik eklenir. Örneğin 2 mm yarıçaplı daire için (0, 20), (10, 35) ve (30, 45) noktalarını girin. Yol, profilin ilk ekseni ve normali N boyunca tanımlanan düzlemde kalır. Profil başlangıç teğetine dik hizalanır.

## Yakalama

**Otomatik** modda imlecin 8 piksel yakınındaki orijin, eksen, çizim noktası, yansıtılan kenar uçları, düz kenar orta noktaları ve dairesel kenar merkezleri önceliklidir. Yeşil işaret yakalanan konumu gösterir. Diğer konumlarda ızgara adımı kullanılır. **Geometri** ızgarayı, **Izgara** geometrik yakalamayı devre dışı bırakır. **Kapalı** ile serbest çizin. Sayısal nokta girişi ızgaraya yuvarlanmaz.

## Geometrik kısıtlar

Çizimdeki sayılar nokta numaralarıdır. Kısıt türünü ve noktaları seçin, gerekirse ölçüyü girip **Kısıtla** düğmesine basın.

- **Sabitle** A noktasının mevcut koordinatlarını korur.
- **Yatay** A ve B noktalarının ikinci koordinatını, **Dikey** ilk koordinatını eşitler.
- **Mesafe** iki nokta arasındaki uzunluğu belirler. Dairenin merkez ve çevre noktaları için bu değer yarıçaptır.
- **Delta X** ve **Delta Y** çizimdeki yatay ve dikey koordinat farklarını B eksi A olarak belirler. Dikdörtgenin iki karşı köşesine uygulandığında genişliği ve yüksekliği yönetir.
- **Paralel**, **Dik** ve **Eşit uzunluk** AB ile CD doğru parçalarını ilişkilendirir. Spline üzerinde ilişki seçilen noktaları birleştiren doğrulara uygulanır. Eğri teğetlerini yönetmez.

Loft kesitlerinin kısıtları birbirinden bağımsızdır. Bir noktayı güncellediğinizde diğer serbest noktalar kısıtlara göre yer değiştirir. Çelişen bir değişiklik reddedilir. Kısıtlar listesinden ilgili satırı seçip **Kısıtı sil** ile kaldırabilirsiniz. Bir noktayı silmek o noktayı kullanan kısıtları da siler.

## Fillet ve Chamfer

Katıyı oluşturduktan sonra **Fillet** ile yuvarlatma yarıçapını veya **Chamfer** ile simetrik pah mesafesini girin. Görünümde veya listede birden fazla kenar seçebilirsiniz. Mavi çizgiler seçili kenarları gösterir. Çakışan kenarlar için modeli döndürün veya listeyi kullanın. Önizlemeden seçime dönmek için **Sketch** düğmesine basın.

Çok büyük ölçülerde veya dar köşelerde işlem başarısız olursa daha küçük bir değer deneyin. İşlem geçmişinde kenarlar numaralarıyla saklanır. Önceki bir adımı değiştirip kenar sayısını veya sırasını değiştirdiğinizde seçimi kontrol edin. Kenar sayısı değişirse ilgili kenar işlemini geri alıp yeniden uygulayın.

## Kayıt ve aktarım

**Tasarımı kaydet** ile düzenlenebilir işlem geçmişini JSON dosyasına yazın. **Aç** aynı geçmişi geri yükler. **STEP kaydet ve Studio'ya ekle** katı modeli doğrulayıp kaydeder ve Region Studio'ya yeni bölge olarak aktarır. Her iki kayıt komutu da tamamlanmış etkin çizimi uygular. Bölgenin kaynak STEP dosyasını proje ile birlikte saklayın. JSON üzerinde sonradan yapılan değişiklikler daha önce aktarılan bölgeyi otomatik güncellemez.
