#include <stdio.h>
int main(void){
    
    int min,max;
    min=10000;
    max=-1;
    int kari;
    int N;
    scanf("%d",&N);
    for(int i=0;i<N;i++){
        
        scanf("%d",&kari);
        if(min>kari)min=kari;
        if(max<kari)max=kari;
    }
    printf("%d",max-min);
    return 0;
}
