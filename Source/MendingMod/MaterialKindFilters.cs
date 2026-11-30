using RimWorld;
using Verse;

namespace MendingMod
{
    /// <summary>
    /// "Made of cloth / leather / metal / wood" checkboxes for item filters (bench bills, the
    /// repair center's bills, stockpiles). An item is made of what MendingUtility.MainMaterial
    /// says: its stuff, or the main material in its build cost. Like vanilla's other "allow..."
    /// filters they start ticked; untick one to leave out gear made of that.
    /// </summary>
    public abstract class SpecialThingFilterWorker_MadeOf : SpecialThingFilterWorker
    {
        protected abstract StuffCategoryDef Category { get; }

        protected virtual bool AppliesTo(ThingDef def) => def.IsApparel || def.IsWeapon;

        public override bool Matches(Thing t)
        {
            if (t == null || !AppliesTo(t.def))
                return false;

            ThingDef material = MendingUtility.MainMaterial(t);
            return material != null && material.stuffProps != null && material.stuffProps.categories != null
                && material.stuffProps.categories.Contains(Category);
        }

        public override bool CanEverMatch(ThingDef def)
        {
            return def != null && AppliesTo(def);
        }
    }

    public class SpecialThingFilterWorker_MadeOfCloth : SpecialThingFilterWorker_MadeOf
    {
        protected override StuffCategoryDef Category => StuffCategoryDefOf.Fabric;
        protected override bool AppliesTo(ThingDef def) => def.IsApparel;
    }

    public class SpecialThingFilterWorker_MadeOfLeather : SpecialThingFilterWorker_MadeOf
    {
        protected override StuffCategoryDef Category => StuffCategoryDefOf.Leathery;
        protected override bool AppliesTo(ThingDef def) => def.IsApparel;
    }

    public class SpecialThingFilterWorker_MadeOfMetal : SpecialThingFilterWorker_MadeOf
    {
        protected override StuffCategoryDef Category => StuffCategoryDefOf.Metallic;
    }

    public class SpecialThingFilterWorker_MadeOfMetal_Apparel : SpecialThingFilterWorker_MadeOfMetal
    {
        protected override bool AppliesTo(ThingDef def) => def.IsApparel;
    }

    public class SpecialThingFilterWorker_MadeOfMetal_Weapons : SpecialThingFilterWorker_MadeOfMetal
    {
        protected override bool AppliesTo(ThingDef def) => def.IsWeapon;
    }

    public class SpecialThingFilterWorker_MadeOfWood : SpecialThingFilterWorker_MadeOf
    {
        protected override StuffCategoryDef Category => StuffCategoryDefOf.Woody;
    }

    public class SpecialThingFilterWorker_MadeOfWood_Apparel : SpecialThingFilterWorker_MadeOfWood
    {
        protected override bool AppliesTo(ThingDef def) => def.IsApparel;
    }

    public class SpecialThingFilterWorker_MadeOfWood_Weapons : SpecialThingFilterWorker_MadeOfWood
    {
        protected override bool AppliesTo(ThingDef def) => def.IsWeapon;
    }
}
