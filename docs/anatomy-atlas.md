# CAD Studio içinde Z-Anatomy

**CAD > Studio > Vücuttan seç** ile ön ve arka iskeleti açın. Bir kemiğe tıklayınca o kemik, mavi noktaya tıklayınca ilgili eklem seti eklenir. Her parça ayrı bir CAD bölgesidir. Bir eklem setini tekrar seçmek mevcut parçaları çoğaltmaz.

- Fare tekerleği ile imlecin altındaki noktaya yakınlaşın veya uzaklaşın. Ctrl tuşuna basmadan sol tuşla sürükleyerek görünümü kaydırın. **Sığdır** ilk görünüme döner.
- **Yan açı** iki çapraz görünüm açar. Üst üste gelen kemikler için sağ tıklayın. **Eklemler** ile mavi noktaları gizleyebilirsiniz.
- Geri veya Esc seçim yapmadan CAD görünümüne döner.

## Birden fazla parça ve dış doku

**Ctrl + sol tuşla sürükleyerek** seçim dikdörtgeni çizin. Tuşu bıraktığınızda alanla kesişen kemikler ve merkezi içeride kalan görünür eklem işaretleri seçime eklenir. Arkada kalan kemikler de dahildir. Yalnız kemikleri seçmek için **Eklemler** seçeneğini kapatın. Çizim sırasında **Esc** sadece dikdörtgeni iptal eder.

**Ctrl + sol tık** ile kemik ve eklem seçin. Turuncu bir öğeye tekrar tıklamak onu seçimden çıkarır. İlk çoklu seçimden sonra Ctrl tuşunu bırakabilirsiniz. Görünüm değiştirirken seçim korunur. **Seçilenleri ekle** veya Enter ile hepsini ekleyin. **Temizle** yalnızca bekleyen seçimi kaldırır. Aynı eklem setlerinin paylaştığı parçalar bir kez eklenir.

**Dış yüzey** işaretliyken işaretçinin altındaki ve seçili bölgelerin dış yüzeyleri görünür. Örneğin sol dirsek ile sol bileği birlikte seçtiğinizde el dahil tek bir sol kol yüzeyi eklenir. Sağ diz seçimi ayak dahil sağ bacağı getirir. Daha önce eklenen kemiklere doku eklemek için aynı bölgeleri bu seçenek açıkken tekrar seçin. Mevcut atlas bölgeleri korunur.

**Anatomi - Z-Anatomy > + Yeni parça > Dış yüzey** listesinden tek başına sağ veya sol kol, sağ veya sol bacak, baş, boyun ve gövde seçilebilir. Her yüzey ayrı bir bölgedir. Görünürlüğünü kendi kartından ayarlayın. Eklem açıları değiştiğinde yüzey kemikleri takip eder. Tek kemikte yaptığınız bağımsız boyut ve konum değişikliklerine otomatik uymaz.

Yüzeyler Z-Anatomy dış bölge parçalarından birleştirilmiştir. Bölge sınırlarında açıklıklar olabilir. Kas, yağ ve deri kalınlığı içeren hacimsel doku modeli olarak kullanılmamalıdır.

## Hacimsel kas, yağ ve deri

1. **Vücuttan seç** ekranında **Kas**, **Yağ** ve **Deri** seçeneklerinden istediğinizi işaretleyin. Deri ve eski Dış yüzey seçeneği birbirini kapatır. Seçim ekranı dokunun kapsadığı bölgeyi gösterir.
2. Örneğin sol dirseğe tıklayın. Aynı koldaki birden fazla kemiği Ctrl ile seçseniz bile her katman bir kez eklenir. Bir katmanı tek başına eklemek için **Anatomi - Z-Anatomy > + Yeni parça** altında türü ve bölgeyi seçin.
3. Düzenlemek için üst listeden ilgili parçayı seçin. Sol kol için adlar Muscle Arm.l, Fat Arm.l ve Dermis Arm.l şeklindedir. Konum, dönüş ve ölçek yalnızca seçili katmana uygulanır. Kartından renk, görünürlük ve saydamlık ayarlanabilir.
4. Deri için 1–4 mm, yağ için 1–10 mm arasında tahmini kalınlık girin ve **Güncelle** düğmesine basın. Varsayılanlar sırasıyla 2 ve 4 mm'dir. Aynı bölgede komşu katmanların sınırları birlikte güncellenir. Bu değerler ölçüm veya klinik referans değildir.
5. **Eklem hareketi** içinde açıyı değiştirin. Aynı bölgedeki üç hacim ortak bir deformasyon alanını izler. **Uygula** ile pozun STL ve ayar dosyalarını kaydedin.

Kas hacmi atlasın kas geometrilerinin bölgesel birleşimidir. Tek tek kaslar veya kas lifleri ayrı modellenmez. Yağ ve deri, dış yüzeye uzaklıktan hesaplanan yaklaşık katmanlardır. Referans ızgarasında 2 mm hücreler kullanılır. CAD sınır yüzeyleri için 4 mm aralıklı örneklerden eş yüzey çıkarılır. Küçük ayrıntılar, ince dokular ve uçlarda yerel kalınlıklar gerçek anatomiden sapabilir. STL kapalı hacim sınırını taşır. Bağımsız dönüşümler ve büyük eklem hareketleri çakışma oluşturabilir. Deformasyon geometriktir. Hacim korunumu, gerilme, temas ve malzeme davranışı çözülmez.

## Sol diz örneği

Ön görünümde ekranın sağındaki dize tıklayın. **Eklem hareketi** içinde açı kaydırıcısını 0 ile 120 derece arasında hareket ettirin. Önizleme sırasında dosya yazılmaz. **Uygula** pozdaki bütün atlas bölgelerini günceller. **Sıfırla** seçili açıyı sıfırlar. Sonucu saklamak için yeniden **Uygula** seçin. Yeni parçaya geçmeden önce bekleyen değişikliği uygulayın.

Set iki çapraz bağ dahil 18 eklem yapısı ile femur, tibia, fibula ve patellayı içerir. Diz fleksiyonunda femur referans alınır, tibia ve fibula beraber döner. Patella ayrı bir yay izler. Başka eklemler eklendiğinde ilgili alt zincir üst eklemi takip eder. Omuz ve kalça için yana açma ve dönme, el bileği için yana sapma ayrı kontrollerdir.

## Tek tek düzenleme

**Anatomi - Z-Anatomy > + Yeni parça** listesini de kullanabilirsiniz.

1. İskelet ve Sol seçeneklerini kullanıp Femur arayın. Ekle'ye basın.
2. En üst listede tekrar + Yeni parça seçin. Aynı şekilde Tibia, Fibula ve Patella ekleyebilirsiniz.
3. Eklem yapıları > Sol > Knee joint altında Anterior cruciate ligament, Posterior cruciate ligament, Medial meniscus veya Lateral meniscus seçin. Her birini ayrı ekleyin. Arama, özgün İngilizce adları ve diz, ön çapraz, menisküs gibi bazı Türkçe karşılıkları destekler.
4. En üst listeden eklenmiş bir yapıyı seçin. X, Y, Z ölçeklerini yüzde, dönüşleri derece ve taşımayı mm olarak girip Güncelle'ye basın. Sıfırla ve ardından Güncelle ilk geometriyi geri getirir.

Tek parça ölçekleme ve dönüşü sınırlayıcı kutunun merkezi çevresinde, eklem hareketinden önce uygulanır. Bu bağımsız düzenlemeler komşuları taşımaz ve atlasın eklem merkezlerini yeniden hesaplamaz.

## Hareket modelinin sınırları

178 bağlantıda 188 açı kontrolü vardır. Atlasın 64 grup adı hem tekil eklemleri hem de kapsayıcı sınıfları içerir. Bazı küçük eklemler birlikte hareket eder. Sabit kafatası birleşimleri ve kapalı kemik halkalarındaki her temas bağımsız hareket ettirilemez. Bazı eksenler [Z-Biomechanics](https://github.com/Z-Anatomy/Models-of-human-anatomy) referansına göre yerleştirilir. Diğerleri atlas geometrisinden tahmin edilir. Açı sınırları [hareket açıklığı tablosu](https://www.nyacp.org/files/6_Musculoskeletal%20Diagnosis_Focus%20on%20Spine%202019.pdf#page=5) ve model varsayımlarına dayanır. Diz için [fleksiyonla birlikte iç dönüş](https://pubmed.ncbi.nlm.nih.gov/12771815/) yaklaşık temsil edilir.

Çapraz bağ uçları femur ve tibia hareketlerine bağlanır. Diğer yumuşak dokuların ağırlıkları çoğunlukla kemik yakınlığından ve yüzey komşuluğundan türetilir. Tek kemiğe bağlanan dokular o kemikle taşınır. Bu geometrik model temas, çarpışma, gerilme veya kuvvet çözmez. Yüksek açılarda yüzeyler kesişebilir. Açı sınırları kişiye özgü veya klinik olarak doğrulanmış değildir.

Parça adlarındaki .l sol, .r sağ tarafı gösterir. Eklem filtresi kaynak koleksiyonlarının hiyerarşisini kullanır. Bazı kaynak nesneleri birkaç yapıyı birlikte içerir. Tüm eklemler seçeneği, belirli bir gruba atanmamış dokuları da gösterir.

Her güncelleme uygulamanın kullanıcı verisi altındaki anatomy klasöründe yeni bir STL ve ayar JSON dosyası oluşturur. Düzenleme için ikisini birlikte koruyun. Eski sürümler otomatik silinmez.

## Kaynak ve kapsam

Atlas bir yetişkin erkek referans modelidir. 277 iskelet nesnesi kemiklerin yanı sıra diş, kıkırdak ve başka yapılar içerir. 409 eklem nesnesi arasında bağlar, kapsüller ve diskler bulunur. Yüzeylerin tamamı kapalı katı değildir. Üretim ve analiz öncesinde ağ bütünlüğünü denetleyin. Klinik kullanım için doğrulanmamıştır.

[Model lisansı ve atıflar](../assets/anatomy/CREDITS.txt) uyarlanan geometriyle birlikte korunmalıdır. Paylaşılan uyarlamalarda değişiklikleri belirtin.

Ana atlas üretildikten sonra aynı Blender ortamında `python tools/build_anatomy_skin.py PATH/Startup.blend` ile dış yüzeyleri oluşturun. Ardından seçim görünümlerini ve parça kimliklerini NumPy, SciPy ve Numba kurulu ortamda `python tools/build_anatomy_picker.py` ile yeniden üretin.

Hacimler için aynı Blender ortamında `python tools/extract_anatomy_muscles.py PATH/Startup.blend TEMP/atlas-muscles.npz` çalıştırın. Ardından uygulama ortamında `python tools/build_anatomy_volumes.py TEMP/atlas-muscles.npz` ile volumes.npz dosyasını üretin. TEMP geçici çıktı dizinini temsil eder.

## Atlası yeniden üretme

[Kaynak arşiv](https://github.com/Z-Anatomy/Models-of-human-anatomy/blob/bb293be456f6d2245191f37752d14ec76894740d/Z-Anatomy.zip) SHA-256 değeri E029688545627BD0214B269E1063143ABB580AAD72B2C2445D6D8A9A0D9DA736.
Arşivden yalnızca Z-Anatomy/Startup.blend dosyasını çıkarın. Python 3.11, bpy 4.3.0 ve NumPy 1.26.4 içeren ayrı bir ortamda proje kökünden `python tools/build_anatomy_atlas.py PATH/Startup.blend` çalıştırın. Normal kullanımda Blender veya internet gerekmez.
